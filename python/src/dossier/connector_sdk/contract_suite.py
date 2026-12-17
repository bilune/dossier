"""Checks every connector must pass, run by each connector's tests against the simulator."""

import dataclasses
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

from dossier.connector_sdk.contract import Connector, Fact, Health, Limits, Outcome, RawSink, Request, Result
from dossier.connector_sdk.memory_sink import MemorySink
from dossier.connector_sdk.resilience import (
    BREAKER_OPEN,
    DEADLINE_EXCEEDED,
    BreakerState,
    Guard,
    MemoryState,
    ResilienceState,
)


def request_for(connector: Connector, identifier: tuple[str, str]) -> Request:
    return Request(
        capability=next(iter(sorted(connector.manifest.capabilities))),
        identifiers=[identifier],
        tenant_id="contract-suite",
        deadline=datetime.now(UTC) + timedelta(seconds=5),
        idempotency_key="contract-suite",
    )


def check_golden_records(connector: Connector, evidence: MemorySink | None = None) -> None:
    """`evidence` is where the snapshots live when the connector cites stored files (mirrors) instead
    of writing to the task's sink."""
    records = connector.golden_records()
    assert records, f"{connector.manifest.name} declares no golden records"
    for request, expected in records:
        sink = MemorySink(connector.manifest.version)
        result = connector.fetch(request, sink)
        assert result.outcome is Outcome.OK, (request.identifiers, result)
        for fact in expected:
            assert any(_matches(fact, actual) for actual in result.facts), (fact, result.facts)
        check_provenance(result.facts, evidence or sink)


def _matches(expected: Fact, actual: Fact) -> bool:
    """Same subject, field and value; the expected country extensions are among the actual ones."""
    return (expected.subject, expected.field, repr(expected.value)) == (
        actual.subject,
        actual.field,
        repr(actual.value),
    ) and expected.country_ext.items() <= actual.country_ext.items()


def check_provenance(facts: Sequence[Fact], sink: MemorySink) -> None:
    for fact in facts:
        assert fact.snapshot_sha256 in sink.payloads, f"fact {fact.field} has no stored snapshot"


def check_outcome(connector: Connector, identifier: tuple[str, str], expected: Outcome) -> None:
    sink = MemorySink(connector.manifest.version)
    result = connector.fetch(request_for(connector, identifier), sink)
    assert result.outcome is expected, result
    if expected is not Outcome.OK:
        assert not result.facts
    if result.error_detail:
        assert identifier[1] not in result.error_detail, "error detail must not carry the identifier"


Inject = Callable[[str | None, int | None], None]
"""Injects `count` failures of a kind into the connector's simulated service (None: until cleared);
a None failure clears the injection."""


SUITE_LIMITS = Limits(rate_per_sec=1000, tenant_rate_per_sec=1000, max_attempts=3, breaker_failures=5)


class _CountingConnector:
    """Counts source calls. Runs under the suite's own limits, so the scenarios do not depend on a
    manifest's quotas."""

    def __init__(self, connector: Connector) -> None:
        self.manifest = dataclasses.replace(connector.manifest, limits=SUITE_LIMITS)
        self._connector, self.calls = connector, 0

    def fetch(self, req: Request, raw_sink: RawSink) -> Result:
        self.calls += 1
        return self._connector.fetch(req, raw_sink)

    def probe(self) -> Health:
        return self._connector.probe()

    def golden_records(self) -> Sequence[tuple[Request, Sequence[Fact]]]:
        return self._connector.golden_records()


class _Clock:
    def __init__(self) -> None:
        self.now = datetime.now(UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


def check_guard(
    connector: Connector, identifier: tuple[str, str], inject: Inject, state: ResilienceState | None = None
) -> None:
    """Every resilience guard path against the simulator's failure injection, on fresh state."""
    counting, clock, state = _CountingConnector(connector), _Clock(), state or MemoryState()
    limits = counting.manifest.limits
    guard = Guard(state, clock=clock, sleep=clock.advance, rng=lambda: 1.0)
    tenants = iter(range(1_000_000))

    def call(deadline: timedelta = timedelta(hours=1)) -> tuple[Result, int]:
        before = counting.calls
        request = Request(
            capability=next(iter(sorted(connector.manifest.capabilities))),
            identifiers=[identifier],
            tenant_id=f"contract-suite-{next(tenants)}",
            deadline=clock.now + deadline,
            idempotency_key="contract-suite",
        )
        result = guard.call(counting, request, MemorySink(connector.manifest.version))
        return result, counting.calls - before

    inject("unavailable", 1)
    result, calls = call()
    assert (result.outcome, calls) == (Outcome.OK, 2), "one transient failure is retried"

    inject("rate_limited", 1)
    result, calls = call()
    assert (result.outcome, calls) == (Outcome.OK, 2), "a source rate limit is retried"

    inject("unavailable", limits.max_attempts)
    result, calls = call()
    assert (result.outcome, calls) == (Outcome.UNAVAILABLE, limits.max_attempts), "retry budget"

    result, calls = call(deadline=timedelta(seconds=-1))
    assert (result.outcome, result.error_detail, calls) == (Outcome.UNAVAILABLE, DEADLINE_EXCEEDED, 0)

    inject("unavailable", None)
    for _ in range(limits.breaker_failures):
        if state.breaker(connector.manifest.name).state is BreakerState.OPEN:
            break
        call()
    assert state.breaker(connector.manifest.name).state is BreakerState.OPEN, "breaker opens"
    inject(None, None)
    result, calls = call()
    assert (result.error_detail, calls) == (BREAKER_OPEN, 0), "an open breaker short-circuits"

    clock.advance(limits.breaker_open_for.total_seconds())
    inject("unavailable", None)
    result, calls = call()
    assert (result.error_detail, calls) == (BREAKER_OPEN, 0), "an unhealthy probe keeps it open"
    assert state.breaker(connector.manifest.name).state is BreakerState.OPEN

    inject(None, None)
    clock.advance(limits.breaker_open_for.total_seconds())
    result, calls = call()
    assert (result.outcome, calls) == (Outcome.OK, 1), "a healthy probe allows a trial call"
    assert state.breaker(connector.manifest.name).state is BreakerState.CLOSED
