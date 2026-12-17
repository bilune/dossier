"""The resilience guard (c4.md §8, ADR 0008). Every connector call goes through it: deadline, circuit
breaker, token buckets, bulkhead and full-jitter retries. Connectors stay pure adapters."""

import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Protocol

from dossier.connector_sdk.contract import (
    RETRYABLE,
    Connector,
    EvidenceUnavailableError,
    Health,
    Limits,
    Outcome,
    RawSink,
    Request,
    Result,
)

DEADLINE_EXCEEDED = "deadline_exceeded"
BREAKER_OPEN = "breaker_open"
LOCAL_RATE_LIMIT = "local_rate_limit"
BULKHEAD_FULL = "bulkhead_full"
EVIDENCE_UNAVAILABLE = "evidence_unavailable"
NEVER_RETRIED = frozenset({DEADLINE_EXCEEDED, BREAKER_OPEN})
BASE_BACKOFF_SECONDS = 0.2
MAX_BACKOFF_SECONDS = 2.0


class BreakerState(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class Admission(StrEnum):
    CLOSED = "closed"
    TRIAL = "trial"


@dataclass(frozen=True)
class Breaker:
    state: BreakerState
    consecutive_failures: int
    opened_at: datetime | None


CLOSED = Breaker(BreakerState.CLOSED, 0, None)


class ResilienceState(Protocol):
    """Shared guard state. Every transition is atomic, so concurrent workers can share it."""

    def breaker(self, connector: str) -> Breaker: ...

    def try_half_open(self, connector: str, open_for: timedelta, now: datetime) -> bool:
        """Move a breaker whose open (or half-open) period is over to half-open; True only for the
        caller that made the move."""
        ...

    def record_success(self, connector: str) -> None:
        """Close a closed or half-open breaker; a late success never closes an open one."""
        ...

    def record_failure(self, connector: str, threshold: int, now: datetime) -> None:
        """Count a failure; open the breaker at the threshold or when it is half-open."""
        ...

    def release_trial(self, connector: str, open_for: timedelta, now: datetime) -> None:
        """Return a half-open breaker to open with its period already over, so the next caller can
        run the trial."""
        ...

    def take_token(self, key: str, rate_per_sec: float, now: datetime) -> bool: ...

    def acquire_slot(self, connector: str, max_concurrency: int) -> int | None: ...

    def release_slot(self, connector: str, slot: int) -> None: ...

    def record_health(self, connector: str, health: Health, now: datetime) -> None: ...


def burst(rate_per_sec: float) -> float:
    return max(1.0, rate_per_sec)


class MemoryState:
    """ResilienceState for one process, used by unit tests and the contract suite."""

    def __init__(self) -> None:
        self.breakers: dict[str, Breaker] = {}
        self.buckets: dict[str, tuple[float, datetime]] = {}
        self.slots: dict[str, set[int]] = {}
        self.health: dict[str, Health] = {}

    def breaker(self, connector: str) -> Breaker:
        return self.breakers.get(connector, CLOSED)

    def try_half_open(self, connector: str, open_for: timedelta, now: datetime) -> bool:
        breaker = self.breaker(connector)
        if breaker.state is BreakerState.CLOSED or breaker.opened_at is None:
            return False
        if breaker.opened_at + open_for > now:
            return False
        self.breakers[connector] = Breaker(BreakerState.HALF_OPEN, breaker.consecutive_failures, now)
        return True

    def record_success(self, connector: str) -> None:
        if self.breaker(connector).state is not BreakerState.OPEN:
            self.breakers[connector] = CLOSED

    def record_failure(self, connector: str, threshold: int, now: datetime) -> None:
        breaker = self.breaker(connector)
        failures = breaker.consecutive_failures + 1
        if breaker.state is BreakerState.HALF_OPEN or failures >= threshold:
            opened_at = now if breaker.state is not BreakerState.OPEN else breaker.opened_at
            self.breakers[connector] = Breaker(BreakerState.OPEN, failures, opened_at)
        else:
            self.breakers[connector] = Breaker(breaker.state, failures, breaker.opened_at)

    def release_trial(self, connector: str, open_for: timedelta, now: datetime) -> None:
        breaker = self.breaker(connector)
        if breaker.state is BreakerState.HALF_OPEN:
            self.breakers[connector] = Breaker(
                BreakerState.OPEN, breaker.consecutive_failures, now - open_for
            )

    def take_token(self, key: str, rate_per_sec: float, now: datetime) -> bool:
        tokens, refilled_at = self.buckets.get(key, (burst(rate_per_sec), now))
        elapsed = max(0.0, (now - refilled_at).total_seconds())
        tokens = min(burst(rate_per_sec), tokens + elapsed * rate_per_sec)
        if tokens < 1:
            return False
        self.buckets[key] = (tokens - 1, max(now, refilled_at))
        return True

    def acquire_slot(self, connector: str, max_concurrency: int) -> int | None:
        taken = self.slots.setdefault(connector, set())
        free = next((slot for slot in range(max_concurrency) if slot not in taken), None)
        if free is not None:
            taken.add(free)
        return free

    def release_slot(self, connector: str, slot: int) -> None:
        self.slots.get(connector, set()).discard(slot)

    def record_health(self, connector: str, health: Health, now: datetime) -> None:
        self.health[connector] = health


def refill_interval(limits: Limits) -> float:
    """Seconds until the slower of the connector and tenant buckets gains a token."""
    return 1 / min(limits.rate_per_sec, limits.tenant_rate_per_sec)


def utcnow() -> datetime:
    return datetime.now(UTC)


class Guard:
    def __init__(
        self,
        state: ResilienceState,
        clock: Callable[[], datetime] = utcnow,
        sleep: Callable[[float], None] = time.sleep,
        rng: Callable[[], float] = random.random,
    ) -> None:
        self.state, self._clock, self._sleep, self._rng = state, clock, sleep, rng

    def call(self, connector: Connector, request: Request, sink: RawSink) -> Result:
        limits = connector.manifest.limits
        result = Result(Outcome.UNAVAILABLE, error_detail=DEADLINE_EXCEEDED)
        attempt = 0
        while attempt < limits.max_attempts:
            result = self._attempt(connector, request, sink)
            if result.error_detail == LOCAL_RATE_LIMIT:
                # Our own bucket is empty, which says nothing about the source: wait for the next
                # token instead of spending an attempt.
                if self._sleep_before(refill_interval(limits) * (0.5 + self._rng()), request):
                    continue
                break
            attempt += 1
            if result.outcome not in RETRYABLE or result.error_detail in NEVER_RETRIED:
                break
            if attempt < limits.max_attempts:
                cap = min(MAX_BACKOFF_SECONDS, BASE_BACKOFF_SECONDS * 2 ** (attempt - 1))
                if not self._sleep_before(self._rng() * cap, request):
                    break
        return result

    def _sleep_before(self, seconds: float, request: Request) -> bool:
        """Sleeps unless waking up would reach the deadline; says whether it slept."""
        if self._clock() + timedelta(seconds=seconds) >= request.deadline:
            return False
        self._sleep(seconds)
        return True

    def is_open(self, connector: Connector) -> bool:
        breaker = self.state.breaker(connector.manifest.name)
        if breaker.state is BreakerState.CLOSED or breaker.opened_at is None:
            return False
        return breaker.opened_at + connector.manifest.limits.breaker_open_for > self._clock()

    def probe(self, connector: Connector) -> Health:
        health = connector.probe()
        self.state.record_health(connector.manifest.name, health, self._clock())
        return health

    def _attempt(self, connector: Connector, request: Request, sink: RawSink) -> Result:
        """One attempt. Local checks (deadline, bulkhead, buckets) come before the half-open move, so
        a denied attempt never takes the trial from another caller."""
        name, limits = connector.manifest.name, connector.manifest.limits
        if request.deadline <= self._clock():
            return Result(Outcome.UNAVAILABLE, error_detail=DEADLINE_EXCEEDED)
        if self.is_open(connector):
            return Result(Outcome.UNAVAILABLE, error_detail=BREAKER_OPEN)
        slot = self.state.acquire_slot(name, limits.max_concurrency)
        if slot is None:
            return Result(Outcome.UNAVAILABLE, error_detail=BULKHEAD_FULL)
        try:
            return self._admitted_call(connector, request, sink)
        finally:
            self.state.release_slot(name, slot)

    def _admitted_call(self, connector: Connector, request: Request, sink: RawSink) -> Result:
        name, limits, now = connector.manifest.name, connector.manifest.limits, self._clock()
        # The tenant bucket goes first, so a throttled tenant never spends the connector's tokens.
        if not (
            self.state.take_token(f"tenant:{request.tenant_id}:{name}", limits.tenant_rate_per_sec, now)
            and self.state.take_token(f"connector:{name}", limits.rate_per_sec, now)
        ):
            return Result(Outcome.RATE_LIMITED, error_detail=LOCAL_RATE_LIMIT)
        admission = self._admit(connector, now)
        if admission is None:
            return Result(Outcome.UNAVAILABLE, error_detail=BREAKER_OPEN)
        result = (
            Result(Outcome.UNAVAILABLE, error_detail=DEADLINE_EXCEEDED)
            if request.deadline <= self._clock()
            else self._fetch(connector, request, sink)
        )
        if result.error_detail in (DEADLINE_EXCEEDED, EVIDENCE_UNAVAILABLE):
            # Our own budget or evidence store failed, which says nothing about the source: hand back
            # the trial if this attempt holds it.
            if admission is Admission.TRIAL:
                self.state.release_trial(name, limits.breaker_open_for, self._clock())
        elif result.outcome is Outcome.UNAVAILABLE:
            self.state.record_failure(name, limits.breaker_failures, self._clock())
        elif result.outcome in (Outcome.OK, Outcome.NOT_FOUND):
            self.state.record_success(name)
        return result

    @staticmethod
    def _fetch(connector: Connector, request: Request, sink: RawSink) -> Result:
        try:
            return connector.fetch(request, sink)
        except EvidenceUnavailableError:
            return Result(Outcome.UNAVAILABLE, error_detail=EVIDENCE_UNAVAILABLE)

    def _admit(self, connector: Connector, now: datetime) -> Admission | None:
        """How the breaker lets this call through, or None; the caller that half-opens it probes first
        and holds the trial."""
        name, limits = connector.manifest.name, connector.manifest.limits
        if self.state.breaker(name).state is BreakerState.CLOSED:
            return Admission.CLOSED
        if not self.state.try_half_open(name, limits.breaker_open_for, now):
            return None
        if self.probe(connector).healthy:
            return Admission.TRIAL
        self.state.record_failure(name, limits.breaker_failures, self._clock())
        return None
