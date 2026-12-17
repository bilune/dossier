"""Claims connector tasks written by the Rails dispatcher and completes them in the same transaction
as the claim's outcome, so a crashed worker leaves the task to be claimed again."""

import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import psycopg
from opentelemetry import metrics, trace
from opentelemetry.propagate import extract
from psycopg.rows import dict_row
from pydantic import ValidationError
from pydantic_core import PydanticSerializationError

from dossier.common.catalog import routes_to_all
from dossier.connector_sdk.contract import (
    Connector,
    Fact,
    Manifest,
    Outcome,
    RawSink,
    Request,
    Result,
    ResultScope,
    Snapshot,
)
from dossier.connector_sdk.memory_sink import MemorySink
from dossier.connector_sdk.registry import Registry
from dossier.connector_sdk.resilience import BREAKER_OPEN, Guard
from dossier.contracts.connector_result import ConnectorResult
from dossier.contracts.connector_result import Fact as ContractFact
from dossier.contracts.connector_result import Snapshot as ContractSnapshot
from dossier.contracts.connector_task import ConnectorTask
from dossier.workers import freshness_cache

CLAIM = """
UPDATE connector_tasks SET status = 'running', claimed_at = now(), attempts = attempts + 1
WHERE id = (
  SELECT id FROM connector_tasks WHERE status = 'pending' ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1
)
RETURNING id, tenant_id, capability, country, identifiers, use, idempotency_key, deadline_at, trace_context
"""
COMPLETE = """
UPDATE connector_tasks
SET status = 'done', connector = %s, outcome = %s, result = %s, completed_at = clock_timestamp(),
    updated_at = clock_timestamp()
WHERE id = %s
"""

tracer = trace.get_tracer("dossier.workers")
meter = metrics.get_meter("dossier.workers")
# RED per connector: rate and errors from the count by outcome, duration from the histogram. A
# screening task counts once per list it asked.
task_count = meter.create_counter(
    "dossier.connector.tasks", description="Connector tasks completed, per connector and outcome"
)
task_duration = meter.create_histogram(
    "dossier.connector.duration",
    unit="s",
    description="Time a connector took to answer a task",
    explicit_bucket_boundaries_advisory=[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30],
)


def count_from_zero(registry: Registry) -> None:
    """Prometheus takes a counter series' first sample as its baseline, so a series born at 1 would
    hide its first task; start every connector's series at 0."""
    for connector in registry.all():
        for capability in connector.manifest.capabilities:
            labels = {"connector": connector.manifest.name, "capability": capability}
            # Only an ok answer is ever reused from cache.
            task_count.add(0, {**labels, "outcome": Outcome.OK.value, "cached": True})
            for outcome in Outcome:
                task_count.add(0, {**labels, "outcome": outcome.value, "cached": False})


def record(connector: str, capability: str, outcome: Outcome, seconds: float, cached: bool = False) -> None:
    labels = {"connector": connector, "capability": capability, "outcome": outcome.value}
    task_count.add(1, {**labels, "cached": cached})
    task_duration.record(seconds, labels)


SinkFactory = Callable[[Manifest], RawSink]


def memory_sinks(manifest: Manifest) -> RawSink:
    return MemorySink(manifest.version)


def run_once(
    conn: psycopg.Connection[Any], registry: Registry, guard: Guard, sinks: SinkFactory = memory_sinks
) -> bool:
    """Claim and run one task; return False when none is pending. A task that cannot run (no
    connector, malformed payload, deadline passed) is completed with a classified outcome, so it
    never blocks the queue."""
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cursor:
        row = cursor.execute(CLAIM).fetchone()
        if row is None:
            return False
        task = _task(row)
        started = time.perf_counter()
        carrier = task.trace_context if task else {}
        with tracer.start_as_current_span("connector_task", context=extract(carrier)) as span:
            span.set_attribute("dossier.capability", row["capability"])
            connectors = registry.for_capability(task.capability, task.country) if task else []
            # Rails stores datetimes as UTC in columns without a time zone.
            deadline = row["deadline_at"].replace(tzinfo=UTC)
            name, scope, cached = None, ResultScope.TENANT, False
            lists: list[tuple[str, Outcome, float]] | None = None
            if task is None or not connectors:
                result = Result(Outcome.INVALID_INPUT, error_detail="no connector or identifiers")
            elif deadline <= datetime.now(UTC):
                result = Result(Outcome.UNAVAILABLE, error_detail="deadline_exceeded")
            else:
                request = Request(
                    capability=task.capability,
                    identifiers=[(i.root[0].root, i.root[1].root) for i in task.identifiers],
                    tenant_id=str(row["tenant_id"]),
                    deadline=deadline,
                    idempotency_key=row["idempotency_key"],
                    trace_context=carrier,
                )
                use = task.use

                def reuse(connector: Connector) -> Result | None:
                    stored = freshness_cache.lookup(conn, connector, request, use)
                    return deserialize(stored) if stored else None

                if routes_to_all(task.capability):
                    lists = []
                    name, scope, result = execute_all(guard, connectors, request, sinks, lists)
                else:
                    connector, result, cached = execute(guard, connectors, request, reuse, sinks)
                    name, scope = connector.manifest.name, connector.manifest.result_scope
            span.set_attribute("dossier.cached", cached)
            try:
                payload = serialize(result, scope, cached).model_dump_json()
            except ValidationError, PydanticSerializationError:
                result = Result(Outcome.PARSE_ERROR, error_detail="connector result breaks its contract")
                payload = serialize(result, scope).model_dump_json()
            span.set_attribute("dossier.outcome", result.outcome.value)
        cursor.execute(COMPLETE, (name, result.outcome.value, payload, row["id"]))
    if lists is None:
        record(name or "none", row["capability"], result.outcome, time.perf_counter() - started, cached)
    for list_name, outcome, seconds in lists or []:
        record(list_name, row["capability"], outcome, seconds)
    return True


def no_reuse(connector: Connector) -> Result | None:
    return None


def execute(
    guard: Guard,
    connectors: list[Connector],
    request: Request,
    reuse: Callable[[Connector], Result | None] = no_reuse,
    sinks: SinkFactory = memory_sinks,
) -> tuple[Connector, Result, bool]:
    """In registry order, answer from the connector's fresh cached result or call it through the
    guard, moving on while its breaker is open; when no connector answers, report the first one's
    short-circuit. The flag tells whether the result came from cache."""
    first: tuple[Connector, Result, bool] | None = None
    for connector in connectors:
        if cached := reuse(connector):
            return connector, cached, True
        result = guard.call(connector, request, sinks(connector.manifest))
        if result.error_detail != BREAKER_OPEN:
            return connector, result, False
        first = first or (connector, result, False)
    assert first is not None, "execute needs at least one connector"
    return first


def execute_all(
    guard: Guard,
    connectors: list[Connector],
    request: Request,
    sinks: SinkFactory = memory_sinks,
    timings: list[tuple[str, Outcome, float]] | None = None,
) -> tuple[str, ResultScope, Result]:
    """Calls every connector; the merged answer is ok only when each one answered ok, since a
    screening that skipped a list cannot clear anyone. Never answered from cache. Returns the
    comma-joined connector names, the narrowest scope and the merged result, and appends each list's
    outcome and duration to `timings`."""
    answers: list[tuple[Connector, Result]] = []
    for connector in connectors:
        started = time.perf_counter()
        answer = guard.call(connector, request, sinks(connector.manifest))
        if timings is not None:
            timings.append((connector.manifest.name, answer.outcome, time.perf_counter() - started))
        answers.append((connector, answer))
    name = ",".join(sorted(c.manifest.name for c in connectors))
    tenant = any(c.manifest.result_scope is ResultScope.TENANT for c in connectors)
    scope = ResultScope.TENANT if tenant else ResultScope.PUBLIC
    if all(r.outcome is Outcome.INVALID_INPUT for _, r in answers):
        return (
            name,
            scope,
            Result(Outcome.INVALID_INPUT, error_detail="identifier does not fit the capability"),
        )
    failed = sorted(c.manifest.name for c, r in answers if r.outcome is not Outcome.OK)
    if failed:
        return name, scope, Result(Outcome.UNAVAILABLE, error_detail=f"list_unavailable: {', '.join(failed)}")
    snapshots = {s.sha256: s for _, r in answers for s in r.snapshots}
    facts = [f for _, r in answers for f in r.facts]
    return name, scope, Result(Outcome.OK, facts=facts, snapshots=list(snapshots.values()))


def _task(row: dict[str, Any]) -> ConnectorTask | None:
    """The task's payload columns as the contract model, or None when they break the contract."""
    try:
        return ConnectorTask.model_validate(
            {key: row[key] for key in ("capability", "country", "identifiers", "use", "trace_context")}
        )
    except ValidationError:
        return None


def serialize(result: Result, scope: ResultScope, cached: bool = False) -> ConnectorResult:
    return ConnectorResult(
        scope=scope.value,
        cached=cached,
        facts=[_fact(f) for f in result.facts],
        snapshots=[
            ContractSnapshot(
                sha256=s.sha256,
                operation=s.operation,
                content_type=s.content_type,
                fetched_at=s.fetched_at,
                connector_version=s.connector_version,
                blob_key=s.blob_key,
            )
            for s in result.snapshots
        ],
        error_detail=result.error_detail,
    )


def deserialize(stored: ConnectorResult) -> Result:
    """A stored ok result back as the connector's Result, to be written again for another task."""
    return Result(
        Outcome.OK,
        facts=[
            Fact(
                subject=(f.subject[0].root, f.subject[1].root),
                field=f.field,
                value=f.value,
                snapshot_sha256=f.snapshot_sha256,
                country_ext=f.country_ext,
                confidence=f.confidence,
            )
            for f in stored.facts
        ],
        snapshots=[
            Snapshot(s.sha256, s.operation, s.content_type, s.fetched_at, s.connector_version, s.blob_key)
            for s in stored.snapshots
        ],
    )


def _fact(fact: Fact) -> ContractFact:
    value = fact.value.isoformat() if isinstance(fact.value, datetime) else fact.value
    return ContractFact.model_validate(
        {
            "subject": list(fact.subject),
            "field": fact.field,
            "value": value,
            "snapshot_sha256": fact.snapshot_sha256,
            "country_ext": dict(fact.country_ext),
            "confidence": fact.confidence,
        }
    )
