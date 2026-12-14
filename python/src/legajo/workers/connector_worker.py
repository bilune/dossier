"""Claims connector tasks written by the Rails dispatcher and completes them in the same transaction
as the claim's outcome, so a crashed worker leaves the task to be claimed again."""

import json
from dataclasses import asdict
from datetime import datetime
from typing import Any

import psycopg
from opentelemetry import trace
from opentelemetry.propagate import extract
from psycopg.rows import dict_row

from legajo.connector_sdk.contract import Fact, Request, Result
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
UPDATE connector_tasks SET status = 'done', connector = %s, outcome = %s, result = %s, completed_at = now()
WHERE id = %s
"""

tracer = trace.get_tracer("legajo.workers")


def run_once(conn: psycopg.Connection[Any], registry: Registry) -> bool:
    """Claim and run one task; return False when none is pending."""
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cursor:
        task = cursor.execute(CLAIM).fetchone()
        if task is None:
            return False
        carrier: dict[str, str] = task["trace_context"] or {}
        with tracer.start_as_current_span("connector_task", context=extract(carrier)) as span:
            span.set_attribute("legajo.capability", task["capability"])
            connector = registry.for_capability(task["capability"], task["country"])[0]
            request = Request(
                capability=task["capability"],
                identifiers=[tuple(i) for i in task["identifiers"]],
                tenant_id=str(task["tenant_id"]),
                deadline=task["deadline_at"],
                idempotency_key=task["idempotency_key"],
                trace_context=carrier,
            )
            result = connector.fetch(request, MemorySink(connector.manifest.version))
            span.set_attribute("legajo.outcome", result.outcome.value)
        cursor.execute(
            COMPLETE,
            (connector.manifest.name, result.outcome.value, json.dumps(serialize(result)), task["id"]),
        )
    return True


def serialize(result: Result) -> dict[str, Any]:
    return {
        "facts": [_fact(f) for f in result.facts],
        "snapshots": [{**asdict(s), "fetched_at": s.fetched_at.isoformat()} for s in result.snapshots],
        "error_detail": result.error_detail,
    }


def _fact(fact: Fact) -> dict[str, Any]:
    value = fact.value.isoformat() if isinstance(fact.value, datetime) else fact.value
    return {**asdict(fact), "subject": list(fact.subject), "value": value}
