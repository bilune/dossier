"""Reuses the latest fresh result of the same connector, capability and identifiers (c4.md §4.2),
within its scope (ADR 0003): any tenant's for public results, only the task's tenant's otherwise."""

import json
from datetime import UTC, datetime
from typing import Any

import psycopg
from pydantic import ValidationError

from dossier.connector_sdk.contract import Connector, Request, ResultScope
from dossier.contracts.connector_result import ConnectorResult

LATEST_OK = """
SELECT result FROM connector_tasks
WHERE connector = %(connector)s AND capability = %(capability)s
  AND md5(identifiers::text) = md5(%(identifiers)s::jsonb::text) AND identifiers = %(identifiers)s::jsonb
  AND outcome = 'ok' AND result->>'scope' = %(scope)s AND result->>'cached' = 'false'
  AND (%(scope)s = 'public' OR tenant_id::text = %(tenant)s)
ORDER BY completed_at DESC
LIMIT 1
"""


def lookup(
    conn: psycopg.Connection[Any], connector: Connector, request: Request, use: str
) -> ConnectorResult | None:
    """The latest source answer (never a cached copy, so a hit cannot hide a newer answer) when it is
    fresh for this use and every fact points at one of its snapshots."""
    window = connector.manifest.freshness.get(use)
    if window is None:
        return None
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
        return None
    try:
        result = ConnectorResult.model_validate_json(json.dumps(row[0]))
    except ValidationError:
        return None
    digests = {s.sha256 for s in result.snapshots}
    if not result.facts or any(f.snapshot_sha256 not in digests for f in result.facts):
        return None
    if min(s.fetched_at for s in result.snapshots) < datetime.now(UTC) - window:
        return None
    return result
