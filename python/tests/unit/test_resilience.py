from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest

from dossier.connector_sdk.contract import (
    Authority,
    EvidenceUnavailableError,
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
from dossier.connector_sdk.memory_sink import MemorySink
from dossier.connector_sdk.resilience import (
    BREAKER_OPEN,
    BULKHEAD_FULL,
    LOCAL_RATE_LIMIT,
    BreakerState,
    Guard,
    MemoryState,
)
from dossier.workers.connector_worker import execute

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


def request(tenant: str = "t", deadline: timedelta = timedelta(minutes=1)) -> Request:
    return Request("entity.tax_status", [("ar.cuit", "30799900013")], tenant, NOW + deadline, "k")


def guard(state: MemoryState | None = None) -> Guard:
    return Guard(state or MemoryState(), clock=lambda: NOW, sleep=lambda _: None, rng=lambda: 0.5)


class SteppingClock:
    """A clock that only moves when the guard sleeps."""

    def __init__(self) -> None:
        self.now, self.slept = NOW, 0.0

    def __call__(self) -> datetime:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)
        self.slept += seconds


def stepping_guard(clock: SteppingClock) -> Guard:
    return Guard(MemoryState(), clock=clock, sleep=clock.sleep, rng=lambda: 0.5)


def test_a_burst_within_the_deadline_waits_for_tokens_and_reaches_the_source() -> None:
    connector = Scripted("a", limits=Limits(tenant_rate_per_sec=2, max_attempts=1))
    clock = SteppingClock()
    subject = stepping_guard(clock)
    results = [subject.call(connector, request(), MemorySink("1")) for _ in range(6)]
    assert [r.outcome for r in results] == [Outcome.OK] * 6
    assert connector.calls == 6
    assert clock.slept > 0


def test_waiting_for_a_token_does_not_spend_the_retry_budget() -> None:
    connector = Scripted("a", [Outcome.UNAVAILABLE], Limits(tenant_rate_per_sec=1, max_attempts=2))
    clock = SteppingClock()
    subject = stepping_guard(clock)
    assert subject.call(connector, request(), MemorySink("1")).outcome is Outcome.OK
    assert connector.calls == 2


def test_a_retry_backs_off_once_even_when_it_also_waits_for_a_token() -> None:
    connector = Scripted("a", [Outcome.UNAVAILABLE], Limits(tenant_rate_per_sec=1, max_attempts=2))
    clock = SteppingClock()
    subject = stepping_guard(clock)
    # 0.1 s retry backoff plus a 1 s token wait fit in 1.15 s; a second backoff would not.
    result = subject.call(connector, request(deadline=timedelta(seconds=1.15)), MemorySink("1"))
    assert (result.outcome, connector.calls) == (Outcome.OK, 2)
    assert clock.slept == pytest.approx(1.1)


@pytest.mark.parametrize(("rate", "tenant_rate"), [(0.0, 5.0), (10.0, -1.0)])
def test_token_rates_must_be_positive(rate: float, tenant_rate: float) -> None:
    with pytest.raises(ValueError, match="positive"):
        Limits(rate_per_sec=rate, tenant_rate_per_sec=tenant_rate)


def test_an_empty_bucket_until_the_deadline_limits_locally_without_calling_the_source() -> None:
    connector = Scripted("a", limits=Limits(tenant_rate_per_sec=1, max_attempts=2))
    clock = SteppingClock()
    subject = stepping_guard(clock)
    assert subject.call(connector, request(), MemorySink("1")).outcome is Outcome.OK
    result = subject.call(connector, request(deadline=timedelta(milliseconds=200)), MemorySink("1"))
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
    connector, result, _ = execute(guard(state), [first, second], request())
    assert (connector.manifest.name, result.outcome, first.calls) == ("second", Outcome.OK, 0)


def test_with_every_breaker_open_the_first_connector_reports_it() -> None:
    state = MemoryState()
    first, second = Scripted("first"), Scripted("second")
    state.record_failure("first", threshold=1, now=NOW)
    state.record_failure("second", threshold=1, now=NOW)
    connector, result, _ = execute(guard(state), [first, second], request())
    assert (connector.manifest.name, result.error_detail) == ("first", BREAKER_OPEN)


def test_only_one_caller_wins_the_half_open_move() -> None:
    state = MemoryState()
    state.record_failure("a", threshold=1, now=NOW)
    later = NOW + timedelta(seconds=30)
    assert state.try_half_open("a", timedelta(seconds=30), later)
    assert not state.try_half_open("a", timedelta(seconds=30), later)
    assert state.try_half_open("a", timedelta(seconds=30), later + timedelta(seconds=30))


def test_a_throttled_tenant_never_spends_the_connector_bucket() -> None:
    connector = Scripted("a", limits=Limits(rate_per_sec=2, tenant_rate_per_sec=1, max_attempts=1))
    subject = guard()
    noisy = request("noisy", deadline=timedelta(milliseconds=200))
    outcomes = [subject.call(connector, noisy, MemorySink("1")).outcome for _ in range(5)]
    assert outcomes == [Outcome.OK] + [Outcome.RATE_LIMITED] * 4
    assert subject.call(connector, request("quiet"), MemorySink("1")).outcome is Outcome.OK


def test_a_late_success_never_closes_an_open_breaker() -> None:
    state = MemoryState()
    state.record_failure("a", threshold=1, now=NOW)
    state.record_success("a")
    assert state.breaker("a").state is BreakerState.OPEN


def test_a_local_deadline_from_the_connector_is_not_a_source_failure() -> None:
    state = MemoryState()
    connector = Scripted("a", limits=Limits(max_attempts=1))
    connector.fetch = lambda req, raw_sink: Result(Outcome.UNAVAILABLE, error_detail="deadline_exceeded")  # type: ignore[method-assign]
    guard(state).call(connector, request(), MemorySink("1"))
    assert state.breaker("a").consecutive_failures == 0


def test_a_locally_denied_attempt_leaves_the_half_open_trial_to_others() -> None:
    state = MemoryState()
    connector = Scripted("a", limits=Limits(max_concurrency=1, max_attempts=1))
    state.record_failure("a", threshold=1, now=NOW - timedelta(minutes=1))
    state.acquire_slot("a", 1)
    assert guard(state).call(connector, request(), MemorySink("1")).error_detail == BULKHEAD_FULL
    assert state.breaker("a").state is BreakerState.OPEN
    state.release_slot("a", 0)
    assert guard(state).call(connector, request(), MemorySink("1")).outcome is Outcome.OK
    assert state.breaker("a").state is BreakerState.CLOSED


def test_bucket_timestamps_never_move_backwards() -> None:
    state = MemoryState()
    later = NOW + timedelta(milliseconds=500)
    assert state.take_token("k", 2, later)
    assert state.take_token("k", 2, NOW)
    assert not state.take_token("k", 2, later)


def test_a_failed_probe_falls_through_to_the_next_connector() -> None:
    state = MemoryState()
    first, second = Scripted("first"), Scripted("second")
    first.probe = lambda: Health(False, 1, "down")  # type: ignore[method-assign]
    state.record_failure("first", threshold=1, now=NOW - timedelta(minutes=1))
    connector, result, _ = execute(guard(state), [first, second], request())
    assert (connector.manifest.name, result.outcome, first.calls) == ("second", Outcome.OK, 0)


def test_a_deadline_spent_by_the_probe_hands_the_trial_back() -> None:
    clock = [NOW]
    state = MemoryState()
    connector = Scripted("a", limits=Limits(max_attempts=1))

    def slow_probe() -> Health:
        clock[0] += timedelta(minutes=2)
        connector.probe = lambda: Health(True, 1, "ok")  # type: ignore[method-assign]
        return Health(True, 120_000, "ok")

    connector.probe = slow_probe  # type: ignore[method-assign]
    state.record_failure("a", threshold=1, now=NOW - timedelta(minutes=1))
    subject = Guard(state, clock=lambda: clock[0], sleep=lambda _: None, rng=lambda: 0.5)
    result = subject.call(connector, request(), MemorySink("1"))
    assert (result.error_detail, connector.calls) == ("deadline_exceeded", 0)
    assert state.breaker("a").state is BreakerState.OPEN
    later = Request("entity.tax_status", [("ar.cuit", "1")], "t", clock[0] + timedelta(minutes=1), "k")
    assert subject.call(connector, later, MemorySink("1")).outcome is Outcome.OK


def test_the_cache_never_overrides_connector_priority() -> None:
    first, second = Scripted("first"), Scripted("second")
    cached = Result(Outcome.OK)

    def reuse(connector: object) -> Result | None:
        return cached if connector is second else None

    connector, _, from_cache = execute(guard(), [first, second], request(), reuse)
    assert (connector.manifest.name, from_cache, first.calls) == ("first", False, 1)


def test_an_evidence_store_failure_is_unavailable_but_not_a_source_failure() -> None:
    state = MemoryState()
    connector = Scripted("a", limits=Limits(max_attempts=1))

    def fetch(req: Request, raw_sink: RawSink) -> Result:
        raise EvidenceUnavailableError("EndpointConnectionError")

    connector.fetch = fetch  # type: ignore[method-assign]
    result = guard(state).call(connector, request(), MemorySink("1"))
    assert (result.outcome, result.error_detail) == (Outcome.UNAVAILABLE, "evidence_unavailable")
    assert state.breaker("a").consecutive_failures == 0


def test_an_attempt_admitted_closed_never_releases_another_callers_trial() -> None:
    state = MemoryState()
    connector = Scripted("a", limits=Limits(max_attempts=1))

    def fetch(req: Request, raw_sink: RawSink) -> Result:
        state.record_failure("a", threshold=1, now=NOW - timedelta(minutes=1))
        state.try_half_open("a", timedelta(seconds=30), NOW)
        raise EvidenceUnavailableError("EndpointConnectionError")

    connector.fetch = fetch  # type: ignore[method-assign]
    guard(state).call(connector, request(), MemorySink("1"))
    assert state.breaker("a").state is BreakerState.HALF_OPEN
