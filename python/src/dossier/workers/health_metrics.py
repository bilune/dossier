"""Gauges of source health for the dashboards: each connector's breaker state and the depth of the
connector task queue per capability. They are read from the database when the metric reader
collects, on its own thread and connection, so every worker reports the shared state."""

from collections.abc import Callable, Iterable
from typing import Any

import psycopg
from opentelemetry import metrics
from opentelemetry.metrics import CallbackOptions, Observation

from dossier.connector_sdk.pg_state import PostgresState
from dossier.connector_sdk.registry import Registry
from dossier.connector_sdk.resilience import BreakerState

BREAKER_LEVELS = {BreakerState.CLOSED: 0, BreakerState.HALF_OPEN: 1, BreakerState.OPEN: 2}
QUEUE_DEPTH = "SELECT capability, count(*) FROM connector_tasks WHERE status = 'pending' GROUP BY capability"


class HealthGauges:
    def __init__(self, registry: Registry, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._registry, self._connect = registry, connect
        self._conn: psycopg.Connection[Any] | None = None
        meter = metrics.get_meter("dossier.workers")
        meter.create_observable_gauge(
            "dossier.connector.breaker_state",
            callbacks=[self.breakers],
            description="Breaker state per connector: 0 closed, 1 half open, 2 open",
        )
        meter.create_observable_gauge(
            "dossier.connector_tasks.pending",
            callbacks=[self.queue],
            description="Connector tasks waiting for a worker",
        )

    def breakers(self, _options: CallbackOptions) -> Iterable[Observation]:
        state = PostgresState(self._connection())
        for connector in self._registry.all():
            name = connector.manifest.name
            yield Observation(BREAKER_LEVELS[state.breaker(name).state], {"connector": name})

    def queue(self, _options: CallbackOptions) -> Iterable[Observation]:
        # Every capability reports, so an emptied queue reads 0 rather than vanishing.
        depth = {c: 0 for connector in self._registry.all() for c in connector.manifest.capabilities}
        depth |= dict(self._connection().execute(QUEUE_DEPTH).fetchall())
        for capability, count in depth.items():
            yield Observation(count, {"capability": capability})

    def _connection(self) -> psycopg.Connection[Any]:
        if self._conn is None or self._conn.closed:
            self._conn = self._connect()
        return self._conn
