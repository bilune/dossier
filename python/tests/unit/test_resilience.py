from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from legajo.connector_sdk.contract import (
    Authority,
    Fact,
    Health,
    Limits,
    Manifest,
    Outcome,
    RawSink,
    Request,
    Result,
    ResultScope,
)
from legajo.connector_sdk.memory_sink import MemorySink
from legajo.connector_sdk.resilience import (
    BREAKER_OPEN,
    BULKHEAD_FULL,
    LOCAL_RATE_LIMIT,
    BreakerState,
    Guard,
    MemoryState,
)
from legajo.workers.connector_worker import execute

NOW = datetime(2026, 12, 14, 12, tzinfo=UTC)


class Scripted:
    """A connector answering with a fixed list of outcomes, then `ok`."""

    def __init__(self, name: str, outcomes: Sequence[Outcome] = (), limits: Limits | None = None) -> None:
        self.manifest = Manifest(
            name=name,
            version="1",
            country="ar",
            capabilities=frozenset({"entity.tax_status"}),
            input_schemes=frozenset({"ar.cuit"}),
            authority=Authority.AUTHORITATIVE,
            result_scope=ResultScope.PUBLIC,
            limits=limits or Limits(),
        )
        self.outcomes, self.calls = list(outcomes), 0

    def fetch(self, req: Request, raw_sink: RawSink) -> Result:
        self.calls += 1
        return Result(self.outcomes.pop(0) if self.outcomes else Outcome.OK)

    def probe(self) -> Health:
        return Health(True, 1, "ok")

    def golden_records(self) -> Sequence[tuple[Request, Sequence[Fact]]]:
        return ()


def request(tenant: str = "t") -> Request:
    return Request("entity.tax_status", [("ar.cuit", "30799900013")], tenant, NOW + timedelta(minutes=1), "k")


def guard(state: MemoryState | None = None) -> Guard:
    return Guard(state or MemoryState(), clock=lambda: NOW, sleep=lambda _: None, rng=lambda: 0.5)


def test_an_empty_tenant_bucket_limits_locally_without_calling_the_source() -> None:
    connector = Scripted("a", limits=Limits(tenant_rate_per_sec=1, max_attempts=2))
    subject = guard()
    assert subject.call(connector, request(), MemorySink("1")).outcome is Outcome.OK
    result = subject.call(connector, request(), MemorySink("1"))
    assert (result.outcome, result.error_detail, connector.calls) == (
        Outcome.RATE_LIMITED,
        LOCAL_RATE_LIMIT,
        1,
    )
    assert subject.call(connector, request("other"), MemorySink("1")).outcome is Outcome.OK


def test_a_full_bulkhead_refuses_without_counting_a_breaker_failure() -> None:
    state = MemoryState()
    connector = Scripted("a", limits=Limits(max_concurrency=1, max_attempts=1))
    state.acquire_slot("a", 1)
    result = guard(state).call(connector, request(), MemorySink("1"))
    assert (result.outcome, result.error_detail, connector.calls) == (Outcome.UNAVAILABLE, BULKHEAD_FULL, 0)
    assert state.breaker("a").consecutive_failures == 0


def test_slots_are_released_after_each_call() -> None:
    state = MemoryState()
    connector = Scripted("a", [Outcome.UNAVAILABLE], Limits(max_concurrency=1))
    assert guard(state).call(connector, request(), MemorySink("1")).outcome is Outcome.OK
    assert state.slots["a"] == set()


def test_not_found_closes_and_parse_errors_leave_the_breaker_alone() -> None:
    state = MemoryState()
    connector = Scripted("a", [Outcome.UNAVAILABLE, Outcome.PARSE_ERROR], Limits(max_attempts=1))
    guard(state).call(connector, request(), MemorySink("1"))
    guard(state).call(connector, request(), MemorySink("1"))
    assert state.breaker("a").consecutive_failures == 1
    connector.outcomes = [Outcome.NOT_FOUND]
    guard(state).call(connector, request(), MemorySink("1"))
    assert state.breaker("a").state is BreakerState.CLOSED
    assert state.breaker("a").consecutive_failures == 0


def test_backoff_never_crosses_the_deadline() -> None:
    sleeps: list[float] = []
    connector = Scripted("a", [Outcome.UNAVAILABLE] * 3)
    subject = Guard(MemoryState(), clock=lambda: NOW, sleep=sleeps.append, rng=lambda: 1.0)
    short = Request("entity.tax_status", [("ar.cuit", "1")], "t", NOW + timedelta(milliseconds=300), "k")
    assert subject.call(connector, short, MemorySink("1")).outcome is Outcome.UNAVAILABLE
    assert (sleeps, connector.calls) == ([0.2], 2)


def test_an_open_breaker_falls_through_to_the_next_connector() -> None:
    state = MemoryState()
    first, second = Scripted("first"), Scripted("second")
    state.record_failure("first", threshold=1, now=NOW)
    connector, result = execute(guard(state), [first, second], request())
    assert (connector.manifest.name, result.outcome, first.calls) == ("second", Outcome.OK, 0)


def test_with_every_breaker_open_the_first_connector_reports_it() -> None:
    state = MemoryState()
    first, second = Scripted("first"), Scripted("second")
    state.record_failure("first", threshold=1, now=NOW)
    state.record_failure("second", threshold=1, now=NOW)
    connector, result = execute(guard(state), [first, second], request())
    assert (connector.manifest.name, result.error_detail) == ("first", BREAKER_OPEN)


def test_only_one_caller_wins_the_half_open_move() -> None:
    state = MemoryState()
    state.record_failure("a", threshold=1, now=NOW)
    later = NOW + timedelta(seconds=30)
    assert state.try_half_open("a", timedelta(seconds=30), later)
    assert not state.try_half_open("a", timedelta(seconds=30), later)
    assert state.try_half_open("a", timedelta(seconds=30), later + timedelta(seconds=30))
