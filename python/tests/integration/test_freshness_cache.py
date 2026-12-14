import json
import os
import uuid
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from legajo.connector_sdk.contract import (
    Authority,
    Fact,
    Health,
    Manifest,
    Outcome,
    RawSink,
    Request,
    Result,
    ResultScope,
)
from legajo.connector_sdk.registry import Registry
from legajo.connector_sdk.resilience import Guard, MemoryState
from legajo.workers.connector_worker import run_once

pytestmark = pytest.mark.integration
TEST_DATABASE = make_conninfo(
    host=os.environ.get("PGHOST", "localhost"),
    port=os.environ.get("PGPORT", "5433"),
    user=os.environ.get("PGUSER", "legajo"),
    password=os.environ.get("PGPASSWORD", "legajo"),
    dbname="legajo_test",
)
TENANTS = ("cache-test-a", "cache-test-b")


class Counting:
    def __init__(self, scope: ResultScope) -> None:
        self.manifest = Manifest(
            name=f"counting_{scope.value}",
            version="1",
            country="ar",
            capabilities=frozenset({"entity.tax_status"}),
            input_schemes=frozenset({"ar.cuit"}),
            authority=Authority.AUTHORITATIVE,
            result_scope=scope,
            freshness={"decision": timedelta(hours=1)},
        )
        self.calls = 0

    def fetch(self, req: Request, raw_sink: RawSink) -> Result:
        self.calls += 1
        snapshot = raw_sink.put(b"{}", "lookup", "application/json")
        fact = Fact(req.identifiers[0], "entity.status", "active", snapshot.sha256)
        return Result(Outcome.OK, facts=[fact], snapshots=[snapshot])

    def probe(self) -> Health:
        return Health(True, 0, "ok")

    def golden_records(self) -> Sequence[tuple[Request, Sequence[Fact]]]:
        return ()


@pytest.fixture
def conn() -> Iterator[psycopg.Connection[Any]]:
    with psycopg.connect(TEST_DATABASE, autocommit=True) as connection:
        connection.execute("DELETE FROM connector_tasks")
        connection.execute("DELETE FROM tenants WHERE name = ANY(%s)", (list(TENANTS),))
        for name in TENANTS:
            connection.execute(
                "INSERT INTO tenants (name, created_at, updated_at) VALUES (%s, now(), now())", (name,)
            )
        yield connection
        connection.execute("DELETE FROM connector_tasks")
        connection.execute("DELETE FROM tenants WHERE name = ANY(%s)", (list(TENANTS),))


def run(conn: psycopg.Connection[Any], connector: Counting, tenant: str, use: str = "decision") -> Any:
    tenant_id = conn.execute("SELECT id FROM tenants WHERE name = %s", (tenant,)).fetchone()
    assert tenant_id
    task_id = uuid.uuid4()
    conn.execute(
        """
        INSERT INTO connector_tasks (id, tenant_id, capability, country, identifiers, use, idempotency_key,
                                     deadline_at, created_at, updated_at)
        VALUES (%s, %s, 'entity.tax_status', 'ar', %s, %s, %s, now() + interval '1 minute', now(), now())
        """,
        (task_id, tenant_id[0], json.dumps([["ar.cuit", "30799900013"]]), use, str(task_id)),
    )
    assert run_once(conn, Registry([connector]), Guard(MemoryState()))
    row = conn.execute("SELECT outcome, result FROM connector_tasks WHERE id = %s", (task_id,)).fetchone()
    assert row
    assert row[0] == "ok"
    return row[1]


def test_a_fresh_public_result_is_reused_across_tenants(conn: psycopg.Connection[Any]) -> None:
    connector = Counting(ResultScope.PUBLIC)
    first = run(conn, connector, "cache-test-a")
    second = run(conn, connector, "cache-test-b")
    assert connector.calls == 1
    assert (first["cached"], second["cached"]) == (False, True)
    assert second["facts"] == first["facts"]
    assert second["snapshots"] == first["snapshots"]


def test_a_tenant_result_is_never_served_to_another_tenant(conn: psycopg.Connection[Any]) -> None:
    connector = Counting(ResultScope.TENANT)
    run(conn, connector, "cache-test-a")
    assert run(conn, connector, "cache-test-b")["cached"] is False
    assert run(conn, connector, "cache-test-a")["cached"] is True
    assert connector.calls == 2


def test_a_stale_result_or_a_use_without_a_window_calls_the_source(conn: psycopg.Connection[Any]) -> None:
    connector = Counting(ResultScope.PUBLIC)
    run(conn, connector, "cache-test-a")
    assert run(conn, connector, "cache-test-a", use="monitoring")["cached"] is False
    stale = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    stale_snapshot = "UPDATE connector_tasks SET result = jsonb_set(result, '{snapshots,0,fetched_at}', %s)"
    conn.execute(
        stale_snapshot,
        (json.dumps(stale),),
    )
    assert run(conn, connector, "cache-test-a")["cached"] is False
    assert connector.calls == 3


def test_a_malformed_or_unprovenanced_result_is_a_miss(conn: psycopg.Connection[Any]) -> None:
    connector = Counting(ResultScope.PUBLIC)
    run(conn, connector, "cache-test-a")
    conn.execute("UPDATE connector_tasks SET result = jsonb_set(result, '{facts,0,snapshot_sha256}', 'null')")
    assert run(conn, connector, "cache-test-a")["cached"] is False
    conn.execute("UPDATE connector_tasks SET result = jsonb_set(result, '{facts}', '\"broken\"')")
    assert run(conn, connector, "cache-test-a")["cached"] is False
    assert connector.calls == 3


def test_a_cached_copy_is_never_reused_as_a_source_answer(conn: psycopg.Connection[Any]) -> None:
    connector = Counting(ResultScope.PUBLIC)
    run(conn, connector, "cache-test-a")
    assert run(conn, connector, "cache-test-b")["cached"] is True
    conn.execute("DELETE FROM connector_tasks WHERE result->>'cached' = 'false'")
    assert run(conn, connector, "cache-test-a")["cached"] is False
