import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from legajo.connector_sdk import contract_suite
from legajo.connector_sdk.contract import Health
from legajo.connector_sdk.pg_state import PostgresState
from legajo.connector_sdk.resilience import BreakerState, Guard
from legajo.connectors.ar_arca_ci.connector import ArcaConstancia

pytestmark = pytest.mark.integration
TEST_DATABASE = make_conninfo(
    host=os.environ.get("PGHOST", "localhost"),
    port=os.environ.get("PGPORT", "5433"),
    user=os.environ.get("PGUSER", "legajo"),
    password=os.environ.get("PGPASSWORD", "legajo"),
    dbname="legajo_test",
)
NOW = datetime(2026, 12, 14, 12, tzinfo=UTC)


@pytest.fixture
def conn() -> Iterator[psycopg.Connection[Any]]:
    with psycopg.connect(TEST_DATABASE, autocommit=True) as connection:
        for table in ("connector_breakers", "rate_buckets", "connector_health"):
            connection.execute(f"DELETE FROM {table}")  # noqa: S608
        yield connection


def test_the_breaker_opens_at_the_threshold_and_half_opens_once(conn: psycopg.Connection[Any]) -> None:
    state = PostgresState(conn)
    state.record_failure("a", threshold=2, now=NOW)
    assert state.breaker("a").state is BreakerState.CLOSED
    state.record_failure("a", threshold=2, now=NOW)
    assert (state.breaker("a").state, state.breaker("a").opened_at) == (BreakerState.OPEN, NOW)
    assert not state.try_half_open("a", timedelta(seconds=30), NOW + timedelta(seconds=29))
    assert state.try_half_open("a", timedelta(seconds=30), NOW + timedelta(seconds=30))
    assert not state.try_half_open("a", timedelta(seconds=30), NOW + timedelta(seconds=30))
    state.record_failure("a", threshold=2, now=NOW + timedelta(seconds=31))
    assert state.breaker("a").state is BreakerState.OPEN
    state.record_success("a")
    assert state.breaker("a").state is BreakerState.OPEN, "a late success never closes an open breaker"
    assert state.try_half_open("a", timedelta(seconds=30), NOW + timedelta(minutes=2))
    state.record_success("a")
    assert state.breaker("a").state is BreakerState.CLOSED
    assert state.breaker("a").consecutive_failures == 0


def test_buckets_refill_at_their_rate(conn: psycopg.Connection[Any]) -> None:
    state = PostgresState(conn)
    assert [state.take_token("k", 2, NOW) for _ in range(3)] == [True, True, False]
    assert state.take_token("k", 2, NOW + timedelta(milliseconds=500))
    assert not state.take_token("k", 2, NOW + timedelta(milliseconds=500))


def test_bucket_timestamps_never_move_backwards(conn: psycopg.Connection[Any]) -> None:
    state, later = PostgresState(conn), NOW + timedelta(milliseconds=500)
    assert state.take_token("k", 2, later)
    assert state.take_token("k", 2, NOW)
    assert not state.take_token("k", 2, later)


def test_a_released_trial_is_due_at_once(conn: psycopg.Connection[Any]) -> None:
    state = PostgresState(conn)
    state.record_failure("a", threshold=1, now=NOW)
    assert state.try_half_open("a", timedelta(seconds=30), NOW + timedelta(seconds=30))
    state.release_trial("a", timedelta(seconds=30), NOW + timedelta(seconds=31))
    assert state.try_half_open("a", timedelta(seconds=30), NOW + timedelta(seconds=31))


def test_bulkhead_slots_are_shared_across_sessions(conn: psycopg.Connection[Any]) -> None:
    with psycopg.connect(TEST_DATABASE, autocommit=True) as other_conn:
        first, second = PostgresState(conn), PostgresState(other_conn)
        assert first.acquire_slot("a", 1) == 0
        assert second.acquire_slot("a", 1) is None
        first.release_slot("a", 0)
        assert second.acquire_slot("a", 1) == 0
        second.release_slot("a", 0)


def test_health_keeps_the_latest_probe(conn: psycopg.Connection[Any]) -> None:
    state = PostgresState(conn)
    state.record_health("a", Health(True, 3, "ok"), NOW)
    state.record_health("a", Health(False, 9, "TransportError"), NOW + timedelta(minutes=1))
    state.record_health("a", Health(True, 1, "late sample"), NOW + timedelta(seconds=30))
    row = conn.execute("SELECT healthy, latency_ms, detail FROM connector_health").fetchall()
    assert row == [(False, 9, "TransportError")]


def test_the_prober_records_an_unhealthy_source(
    conn: psycopg.Connection[Any], arca: ArcaConstancia, sim: TestClient
) -> None:
    sim.post("/_control/inject", json={"service": "constancia", "failure": "unavailable"})  # pyright: ignore[reportUnknownMemberType]
    Guard(PostgresState(conn)).probe(arca)
    row = conn.execute(
        "SELECT healthy, detail FROM connector_health WHERE connector = 'ar_arca_ci'"
    ).fetchone()
    assert row == (False, "TransportError")


def test_arca_passes_the_guard_checks_on_postgres_state(
    conn: psycopg.Connection[Any], arca: ArcaConstancia, sim: TestClient
) -> None:
    def inject(failure: str | None, count: int | None) -> None:
        if failure is None:
            sim.post("/_control/clear", json={"service": "constancia"})  # pyright: ignore[reportUnknownMemberType]
        else:
            body = {"service": "constancia", "failure": failure, "count": count}
            sim.post("/_control/inject", json=body)  # pyright: ignore[reportUnknownMemberType]

    contract_suite.check_guard(arca, ("ar.cuit", "30799900013"), inject, PostgresState(conn))
