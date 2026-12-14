import json
import os
import uuid
from collections.abc import Iterator
from typing import Any

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from legajo.connector_sdk.registry import Registry
from legajo.connectors.system_echo import SystemEcho
from legajo.workers.connector_worker import run_once

pytestmark = pytest.mark.integration
TEST_DATABASE = make_conninfo(
    host=os.environ.get("PGHOST", "localhost"),
    port=os.environ.get("PGPORT", "5433"),
    user=os.environ.get("PGUSER", "legajo"),
    password=os.environ.get("PGPASSWORD", "legajo"),
    dbname="legajo_test",
)


@pytest.fixture
def conn() -> Iterator[psycopg.Connection[Any]]:
    with psycopg.connect(TEST_DATABASE, autocommit=True) as connection:
        connection.execute("DELETE FROM connector_tasks")
        yield connection
        connection.execute("DELETE FROM connector_tasks")


def test_claims_runs_and_completes_a_pending_task(conn: psycopg.Connection[Any]) -> None:
    tenant = conn.execute(
        "INSERT INTO tenants (name, created_at, updated_at) VALUES ('t', now(), now()) RETURNING id"
    ).fetchone()
    assert tenant
    traceparent = "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01"
    conn.execute(
        """
        INSERT INTO connector_tasks (id, tenant_id, capability, country, identifiers, idempotency_key,
                                     deadline_at, trace_context, created_at, updated_at)
        VALUES (%s, %s, 'system.echo', 'ar', %s, %s, now() + interval '1 minute', %s, now(), now())
        """,
        (
            uuid.uuid4(),
            tenant[0],
            json.dumps([["system.text", "hello"]]),
            str(uuid.uuid4()),
            json.dumps({"traceparent": traceparent}),
        ),
    )

    assert run_once(conn, Registry([SystemEcho()]))
    assert not run_once(conn, Registry([SystemEcho()]))

    row = conn.execute("SELECT status, outcome, connector, result, attempts FROM connector_tasks").fetchone()
    assert row is not None
    status, outcome, connector, result, attempts = row
    assert (status, outcome, connector, attempts) == ("done", "ok", "system_echo", 1)
    assert result["facts"][0]["value"] == "hello"
    conn.execute("DELETE FROM connector_tasks")
    conn.execute("DELETE FROM tenants WHERE id = %s", (tenant[0],))
