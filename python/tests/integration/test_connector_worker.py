import json
import uuid
from collections.abc import Iterator
from typing import Any
from unittest.mock import patch

import psycopg
import pytest
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader, MetricsData
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from dossier.common.settings import database_url_from_pg_env
from dossier.connector_sdk.contract import Fact, Outcome, RawSink, Request, Result
from dossier.connector_sdk.pg_state import PostgresState
from dossier.connector_sdk.registry import Registry
from dossier.connector_sdk.resilience import Guard
from dossier.connectors.system_echo import SystemEcho
from dossier.contracts.connector_result import ConnectorResult
from dossier.workers import connector_worker
from dossier.workers.connector_worker import run_once
from dossier.workers.health_metrics import HealthGauges

pytestmark = pytest.mark.integration
TEST_DATABASE = database_url_from_pg_env("dossier_test")
TRACEPARENT = "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01"


@pytest.fixture
def conn() -> Iterator[psycopg.Connection[Any]]:
    with psycopg.connect(TEST_DATABASE, autocommit=True) as connection:
        connection.execute("DELETE FROM connector_tasks")
        connection.execute("DELETE FROM tenants WHERE name = 'worker-test'")
        yield connection
        connection.execute("DELETE FROM connector_tasks")
        connection.execute("DELETE FROM tenants WHERE name = 'worker-test'")


@pytest.fixture
def guard() -> Iterator[Guard]:
    with psycopg.connect(TEST_DATABASE, autocommit=True) as state_conn:
        state_conn.execute("DELETE FROM connector_breakers")
        state_conn.execute("DELETE FROM rate_buckets")
        yield Guard(PostgresState(state_conn))


def enqueue(
    conn: psycopg.Connection[Any], capability: str, identifiers: Any, deadline: str = "1 minute"
) -> None:
    insert_tenant = (
        "INSERT INTO tenants (name, created_at, updated_at) VALUES ('worker-test', now(), now()) RETURNING id"
    )
    tenant = conn.execute(insert_tenant).fetchone()
    assert tenant
    conn.execute(
        """
        INSERT INTO connector_tasks (id, tenant_id, capability, country, identifiers, idempotency_key,
                                     deadline_at, trace_context, created_at, updated_at)
        VALUES (%s, %s, %s, 'ar', %s, %s, now() + %s::interval, %s, clock_timestamp(), now())
        """,
        (
            uuid.uuid4(),
            tenant[0],
            capability,
            json.dumps(identifiers),
            str(uuid.uuid4()),
            deadline,
            json.dumps({"traceparent": TRACEPARENT}),
        ),
    )


def outcomes(conn: psycopg.Connection[Any]) -> list[tuple[Any, ...]]:
    query = "SELECT capability, status, outcome, connector, attempts FROM connector_tasks ORDER BY created_at"
    return conn.execute(query).fetchall()


def test_claims_runs_and_completes_a_pending_task(conn: psycopg.Connection[Any], guard: Guard) -> None:
    enqueue(conn, "system.echo", [["system.text", "hello"]])

    assert run_once(conn, Registry([SystemEcho()]), guard)
    assert not run_once(conn, Registry([SystemEcho()]), guard)

    assert outcomes(conn) == [("system.echo", "done", "ok", "system_echo", 1)]
    result = conn.execute("SELECT result FROM connector_tasks").fetchone()
    assert result
    assert result[0]["facts"][0]["value"] == "hello"


def test_tasks_that_cannot_run_are_classified_and_do_not_block(
    conn: psycopg.Connection[Any], guard: Guard
) -> None:
    enqueue(conn, "unknown.capability", [["system.text", "x"]])
    enqueue(conn, "system.echo", {"system.text": "not a list of pairs"})
    enqueue(conn, "system.echo", [["system.text", "late"]], deadline="-1 second")
    enqueue(conn, "system.echo", [["system.text", "hello"]])

    while run_once(conn, Registry([SystemEcho()]), guard):
        pass

    assert outcomes(conn) == [
        ("unknown.capability", "done", "invalid_input", None, 1),
        ("system.echo", "done", "invalid_input", None, 1),
        ("system.echo", "done", "unavailable", None, 1),
        ("system.echo", "done", "ok", "system_echo", 1),
    ]


def points(data: MetricsData | None, name: str) -> dict[tuple[tuple[str, Any], ...], Any]:
    """Each data point of the named metric by its sorted attributes: a sum's value, a gauge's value
    or a histogram's count."""
    assert data
    found: dict[tuple[tuple[str, Any], ...], Any] = {}
    for resource in data.resource_metrics:
        for scope in resource.scope_metrics:
            for metric in (m for m in scope.metrics if m.name == name):
                for point in metric.data.data_points:
                    value = getattr(point, "value", None)
                    found[key(dict(point.attributes or {}))] = (
                        value if value is not None else getattr(point, "count", None)
                    )
    return found


def key(attributes: dict[str, Any]) -> tuple[tuple[str, Any], ...]:
    return tuple(sorted(attributes.items()))


def test_tasks_are_counted_and_timed_per_connector_and_outcome(
    conn: psycopg.Connection[Any], guard: Guard
) -> None:
    reader = InMemoryMetricReader()
    meter = MeterProvider(metric_readers=[reader]).get_meter("test")
    enqueue(conn, "system.echo", [["system.text", "hello"]])
    enqueue(conn, "unknown.capability", [["system.text", "x"]])

    with (
        patch.object(connector_worker, "task_count", meter.create_counter("dossier.connector.tasks")),
        patch.object(connector_worker, "task_duration", meter.create_histogram("dossier.connector.duration")),
    ):
        while run_once(conn, Registry([SystemEcho()]), guard):
            pass

    data = reader.get_metrics_data()
    echo = {"capability": "system.echo", "connector": "system_echo", "outcome": "ok"}
    unknown = {"capability": "unknown.capability", "connector": "none", "outcome": "invalid_input"}
    assert points(data, "dossier.connector.tasks") == {
        key({**echo, "cached": False}): 1,
        key({**unknown, "cached": False}): 1,
    }
    assert points(data, "dossier.connector.duration") == {key(echo): 1, key(unknown): 1}


def test_counters_start_at_zero_for_every_connector() -> None:
    reader = InMemoryMetricReader()
    meter = MeterProvider(metric_readers=[reader]).get_meter("test")

    with patch.object(connector_worker, "task_count", meter.create_counter("dossier.connector.tasks")):
        connector_worker.count_from_zero(Registry([SystemEcho()]))

    tasks = points(reader.get_metrics_data(), "dossier.connector.tasks")
    assert set(tasks.values()) == {0}
    assert (
        key(
            {
                "capability": "system.echo",
                "connector": "system_echo",
                "outcome": "unavailable",
                "cached": False,
            }
        )
        in tasks
    )


def test_health_gauges_read_breakers_and_queue_depth(conn: psycopg.Connection[Any], guard: Guard) -> None:
    reader = InMemoryMetricReader()
    enqueue(conn, "system.echo", [["system.text", "a"]])
    enqueue(conn, "system.echo", [["system.text", "b"]])
    conn.execute(
        "INSERT INTO connector_breakers (connector, state, consecutive_failures, opened_at, updated_at) "
        "VALUES ('system_echo', 'open', 5, now(), now())"
    )

    with patch(
        "dossier.workers.health_metrics.metrics.get_meter", MeterProvider(metric_readers=[reader]).get_meter
    ):
        HealthGauges(Registry([SystemEcho()]), lambda: psycopg.connect(TEST_DATABASE, autocommit=True))
        data = reader.get_metrics_data()

    assert points(data, "dossier.connector.breaker_state") == {(("connector", "system_echo"),): 2}
    assert points(data, "dossier.connector_tasks.pending") == {(("capability", "system.echo"),): 2}


def test_the_worker_span_continues_the_trace_written_by_rails(
    conn: psycopg.Connection[Any], guard: Guard
) -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    enqueue(conn, "system.echo", [["system.text", "hello"]])

    with patch.object(connector_worker, "tracer", provider.get_tracer("test")):
        run_once(conn, Registry([SystemEcho()]), guard)

    (span,) = exporter.get_finished_spans()
    assert span.context is not None
    assert f"{span.context.trace_id:032x}" == TRACEPARENT.split("-")[1]


def test_the_result_follows_its_contract(conn: psycopg.Connection[Any], guard: Guard) -> None:
    enqueue(conn, "system.echo", [["system.text", "hello"]])
    run_once(conn, Registry([SystemEcho()]), guard)

    row = conn.execute("SELECT result FROM connector_tasks").fetchone()
    assert row
    assert ConnectorResult.model_validate_json(json.dumps(row[0])).facts[0].value == "hello"


class BrokenEcho(SystemEcho):
    """Returns facts that fail validation ("bad digest") or serialization (undecodable bytes)."""

    def fetch(self, req: Request, raw_sink: RawSink) -> Result:
        if req.identifiers[0][1] == "bad digest":
            return Result(Outcome.OK, facts=[Fact(("system.text", "x"), "system.echo", "x", "not-a-digest")])
        return Result(Outcome.OK, facts=[Fact(("system.text", "x"), "system.echo", b"\xff", None)])


def test_a_result_that_breaks_its_contract_is_classified_and_does_not_block(
    conn: psycopg.Connection[Any], guard: Guard
) -> None:
    enqueue(conn, "system.echo", [["system.text", "bad digest"]])
    enqueue(conn, "system.echo", [["system.text", "bad bytes"]])
    assert run_once(conn, Registry([BrokenEcho()]), guard)
    assert run_once(conn, Registry([BrokenEcho()]), guard)
    enqueue(conn, "system.echo", [["system.text", "hello"]])
    assert run_once(conn, Registry([SystemEcho()]), guard)

    assert [row[2] for row in outcomes(conn)] == ["parse_error", "parse_error", "ok"]
