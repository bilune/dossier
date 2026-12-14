"""Reuses the latest fresh result of the same connector, capability and identifiers (c4.md §4.2),
within its scope (ADR 0003): any tenant's for public results, only the task's tenant's otherwise."""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import psycopg

from legajo.connector_sdk.contract import Connector, Request, ResultScope
from legajo.contracts.connector_result import ConnectorResult

LATEST_OK = """
SELECT result FROM connector_tasks
WHERE connector = %(connector)s AND capability = %(capability)s AND identifiers = %(identifiers)s::jsonb
  AND outcome = 'ok' AND result->>'scope' = %(scope)s
  AND (%(scope)s = 'public' OR tenant_id::text = %(tenant)s)
ORDER BY completed_at DESC
LIMIT 1
"""


def lookup(
    conn: psycopg.Connection[Any], connectors: Sequence[Connector], request: Request, use: str
) -> tuple[Connector, ConnectorResult] | None:
    for connector in connectors:
        window = connector.manifest.freshness.get(use)
        if window is None:
            continue
        row = conn.execute(
            LATEST_OK,
            {
                "connector": connector.manifest.name,
                "capability": request.capability,
                "identifiers": json.dumps([list(i) for i in request.identifiers]),
                "scope": ResultScope(connector.manifest.result_scope).value,
                "tenant": request.tenant_id,
            },
        ).fetchone()
        if row is None:
            continue
        result = ConnectorResult.model_validate_json(json.dumps(row[0]))
        fetched = [s.fetched_at for s in result.snapshots]
        if result.facts and fetched and min(fetched) >= datetime.now(UTC) - window:
            return connector, result
    return None
