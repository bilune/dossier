"""Failure injection: calls to a service fail the chosen way for the next N calls, for a number of
seconds, or until cleared."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum


class Failure(StrEnum):
    UNAVAILABLE = "unavailable"
    RATE_LIMITED = "rate_limited"
    SOAP_FAULT = "soap_fault"
    MALFORMED = "malformed"


@dataclass
class Injection:
    failure: Failure
    remaining: int | None
    until: float | None

    def active(self, now: float) -> bool:
        if self.remaining is not None and self.remaining <= 0:
            return False
        return self.until is None or now < self.until


class Control:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._injections: dict[str, Injection] = {}
        self._clock = clock

    def inject(self, service: str, failure: Failure, count: int | None, seconds: float | None) -> None:
        until = self._clock() + seconds if seconds is not None else None
        self._injections[service] = Injection(failure, count, until)

    def clear(self, service: str) -> None:
        self._injections.pop(service, None)

    def reset(self) -> None:
        self._injections.clear()

    def take(self, service: str) -> Failure | None:
        injection = self._injections.get(service)
        if not injection or not injection.active(self._clock()):
            return None
        if injection.remaining is not None:
            injection.remaining -= 1
        return injection.failure
