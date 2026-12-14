"""Failure injection: the next N calls to a service fail the chosen way."""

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
    remaining: int


class Control:
    def __init__(self) -> None:
        self._injections: dict[str, Injection] = {}

    def inject(self, service: str, failure: Failure, count: int) -> None:
        self._injections[service] = Injection(failure, count)

    def reset(self) -> None:
        self._injections.clear()

    def take(self, service: str) -> Failure | None:
        injection = self._injections.get(service)
        if not injection or injection.remaining <= 0:
            return None
        injection.remaining -= 1
        return injection.failure
