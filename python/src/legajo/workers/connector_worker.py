"""Claims connector tasks written by the Rails dispatcher and completes them in the same transaction
as the claim's outcome, so a crashed worker leaves the task to be claimed again."""

import json
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any, cast

import psycopg
from opentelemetry import trace
from opentelemetry.propagate import extract
from psycopg.rows import dict_row

from legajo.connector_sdk.contract import Fact, Outcome, Request, Result
from legajo.connector_sdk.memory_sink import MemorySink
from legajo.connector_sdk.registry import Registry

CLAIM = """
UPDATE connector_tasks SET status = 'running', claimed_at = now(), attempts = attempts + 1
WHERE id = (
  SELECT id FROM connector_tasks WHERE status = 'pending' ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1
)
RETURNING id, tenant_id, capability, country, identifiers, idempotency_key, deadline_at, trace_context
"""
COMPLETE = """
UPDATE connector_tasks
SET status = 'done', connector = %s, outcome = %s, result = %s, completed_at = clock_timestamp(),
    updated_at = clock_timestamp()
WHERE id = %s
"""

tracer = trace.get_tracer("legajo.workers")


def run_once(conn: psycopg.Connection[Any], registry: Registry) -> bool:
    """Claim and run one task; return False when none is pending. A task that cannot run (no
    connector, malformed payload, deadline passed) is completed with a classified outcome, so it
    never blocks the queue."""
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cursor:
        task = cursor.execute(CLAIM).fetchone()
        if task is None:
            return False
        carrier = _string_map(task["trace_context"])
        with tracer.start_as_current_span("connector_task", context=extract(carrier)) as span:
            span.set_attribute("legajo.capability", task["capability"])
            connectors = registry.for_capability(task["capability"], task["country"])
            identifiers = _identifiers(task["identifiers"])
            # Rails stores datetimes as UTC in columns without a time zone.
            deadline = task["deadline_at"].replace(tzinfo=UTC)
            if not connectors or not identifiers:
                name, result = None, Result(Outcome.INVALID_INPUT, error_detail="no connector or identifiers")
            elif deadline <= datetime.now(UTC):
                name, result = None, Result(Outcome.UNAVAILABLE, error_detail="deadline_exceeded")
            else:
                connector = connectors[0]
                request = Request(
                    capability=task["capability"],
                    identifiers=identifiers,
                    tenant_id=str(task["tenant_id"]),
                    deadline=deadline,
                    idempotency_key=task["idempotency_key"],
                    trace_context=carrier,
                )
                name, result = (
                    connector.manifest.name,
                    connector.fetch(request, MemorySink(connector.manifest.version)),
                )
            span.set_attribute("legajo.outcome", result.outcome.value)
        cursor.execute(COMPLETE, (name, result.outcome.value, json.dumps(serialize(result)), task["id"]))
    return True


def _identifiers(raw: Any) -> list[tuple[str, str]]:
    """Identifiers arrive as a JSON list of [scheme, value] string pairs; anything else is rejected."""
    if not isinstance(raw, list):
        return []
    pairs: list[tuple[str, str]] = []
    for item in cast(list[Any], raw):
        if not (isinstance(item, list) and len(cast(list[Any], item)) == 2):
            return []
        scheme, value = cast(list[Any], item)
        if not (isinstance(scheme, str) and isinstance(value, str)):
            return []
        pairs.append((scheme, value))
    return pairs


def _string_map(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in cast(dict[Any, Any], raw).items() if isinstance(k, str) and isinstance(v, str)}


def serialize(result: Result) -> dict[str, Any]:
    return {
        "facts": [_fact(f) for f in result.facts],
        "snapshots": [{**asdict(s), "fetched_at": s.fetched_at.isoformat()} for s in result.snapshots],
        "error_detail": result.error_detail,
    }


def _fact(fact: Fact) -> dict[str, Any]:
    value = fact.value.isoformat() if isinstance(fact.value, datetime) else fact.value
    return {**asdict(fact), "subject": list(fact.subject), "value": value}
