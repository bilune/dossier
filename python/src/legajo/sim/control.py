"""Failure injection: calls to a service fail the chosen way for the next N calls, for a number of
seconds, or until cleared."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from fastapi import Response

from legajo.sim import soap as soap_xml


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

    def response(self, service: str, soap: bool = False) -> Response | None:
        """The injected failure's HTTP answer for the next call to `service`, if one is due."""
        failure = self.take(service)
        if failure is Failure.UNAVAILABLE:
            return Response(status_code=503)
        if failure is Failure.RATE_LIMITED:
            return Response(status_code=429)
        if failure is Failure.SOAP_FAULT and soap:
            fault = soap_xml.fault("soap:Server", "Internal error")
            return Response(fault, status_code=500, media_type=soap_xml.XML)
        if failure is Failure.SOAP_FAULT:
            return Response(status_code=500)
        if failure is Failure.MALFORMED:
            return Response(
                "<not-xml" if soap else "{not json", media_type=soap_xml.XML if soap else "application/json"
            )
        return None
