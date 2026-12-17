"""ResilienceState in Postgres (ADR 0017 P-2). Every transition is one statement, so workers sharing
the tables never lose a failure or both win a half-open move. It needs its own autocommit
connection: the worker's claim transaction stays open during the call."""

from datetime import datetime, timedelta
from typing import Any

import psycopg

from dossier.connector_sdk.contract import Health
from dossier.connector_sdk.resilience import CLOSED, Breaker, BreakerState, burst

TRY_HALF_OPEN = """
UPDATE connector_breakers SET state = 'half_open', opened_at = %(now)s, updated_at = %(now)s
WHERE connector = %(connector)s AND state IN ('open', 'half_open') AND opened_at <= %(due)s
RETURNING connector
"""
RECORD_FAILURE = """
INSERT INTO connector_breakers AS b (connector, state, consecutive_failures, opened_at, updated_at)
VALUES (%(connector)s, CASE WHEN %(threshold)s <= 1 THEN 'open' ELSE 'closed' END, 1,
        CASE WHEN %(threshold)s <= 1 THEN %(now)s END, %(now)s)
ON CONFLICT (connector) DO UPDATE SET
  consecutive_failures = b.consecutive_failures + 1,
  state = CASE WHEN b.state = 'half_open' OR b.consecutive_failures + 1 >= %(threshold)s
               THEN 'open' ELSE b.state END,
  opened_at = CASE WHEN b.state = 'open' THEN b.opened_at
                   WHEN b.state = 'half_open' OR b.consecutive_failures + 1 >= %(threshold)s THEN %(now)s
                   ELSE b.opened_at END,
  updated_at = %(now)s
"""
RECORD_SUCCESS = """
UPDATE connector_breakers SET state = 'closed', consecutive_failures = 0, opened_at = NULL,
  updated_at = now()
WHERE connector = %s AND state <> 'open' AND (state = 'half_open' OR consecutive_failures > 0)
"""
RELEASE_TRIAL = """
UPDATE connector_breakers SET state = 'open', opened_at = %(due)s, updated_at = %(now)s
WHERE connector = %(connector)s AND state = 'half_open'
"""
# The WHERE on the update refuses the take, and leaves the row alone, when less than one token is left.
TAKE_FROM_BUCKET = """
INSERT INTO rate_buckets AS b (key, tokens, refilled_at) VALUES (%(key)s, %(burst)s - 1, %(now)s)
ON CONFLICT (key) DO UPDATE SET
  tokens = LEAST(%(burst)s,
                 b.tokens + GREATEST(0, EXTRACT(EPOCH FROM %(now)s - b.refilled_at)) * %(rate)s) - 1,
  refilled_at = GREATEST(b.refilled_at, %(now)s)
WHERE LEAST(%(burst)s,
            b.tokens + GREATEST(0, EXTRACT(EPOCH FROM %(now)s - b.refilled_at)) * %(rate)s) >= 1
RETURNING tokens
"""
RECORD_HEALTH = """
INSERT INTO connector_health (connector, healthy, latency_ms, detail, checked_at)
VALUES (%s, %s, %s, %s, %s)
ON CONFLICT (connector) DO UPDATE SET healthy = EXCLUDED.healthy, latency_ms = EXCLUDED.latency_ms,
  detail = EXCLUDED.detail, checked_at = EXCLUDED.checked_at
WHERE connector_health.checked_at <= EXCLUDED.checked_at
"""


class PostgresState:
    def __init__(self, conn: psycopg.Connection[Any]) -> None:
        if not conn.autocommit:
            raise ValueError("PostgresState needs an autocommit connection of its own")
        self._conn = conn

    def breaker(self, connector: str) -> Breaker:
        row = self._conn.execute(
            "SELECT state, consecutive_failures, opened_at FROM connector_breakers WHERE connector = %s",
            (connector,),
        ).fetchone()
        return Breaker(BreakerState(row[0]), row[1], row[2]) if row else CLOSED

    def try_half_open(self, connector: str, open_for: timedelta, now: datetime) -> bool:
        params = {"connector": connector, "now": now, "due": now - open_for}
        return self._conn.execute(TRY_HALF_OPEN, params).fetchone() is not None

    def record_success(self, connector: str) -> None:
        self._conn.execute(RECORD_SUCCESS, (connector,))

    def record_failure(self, connector: str, threshold: int, now: datetime) -> None:
        self._conn.execute(RECORD_FAILURE, {"connector": connector, "threshold": threshold, "now": now})

    def release_trial(self, connector: str, open_for: timedelta, now: datetime) -> None:
        self._conn.execute(RELEASE_TRIAL, {"connector": connector, "due": now - open_for, "now": now})

    def take_token(self, key: str, rate_per_sec: float, now: datetime) -> bool:
        params = {"key": key, "rate": rate_per_sec, "burst": burst(rate_per_sec), "now": now}
        return self._conn.execute(TAKE_FROM_BUCKET, params).fetchone() is not None

    def acquire_slot(self, connector: str, max_concurrency: int) -> int | None:
        for slot in range(max_concurrency):
            row = self._conn.execute(
                "SELECT pg_try_advisory_lock(hashtext(%s), %s)", (f"bulkhead:{connector}", slot)
            ).fetchone()
            if row and row[0]:
                return slot
        return None

    def release_slot(self, connector: str, slot: int) -> None:
        self._conn.execute("SELECT pg_advisory_unlock(hashtext(%s), %s)", (f"bulkhead:{connector}", slot))

    def record_health(self, connector: str, health: Health, now: datetime) -> None:
        self._conn.execute(RECORD_HEALTH, (connector, health.healthy, health.latency_ms, health.detail, now))
