import time
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, cast

import httpx

from dossier.common.cuit import normalize
from dossier.connector_sdk.contract import (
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
from dossier.connector_sdk.deadline import DeadlineExceededError, budget

DEBTS = "credit.debts"
REJECTED_CHECKS = "credit.rejected_checks"
CALL_TIMEOUT_SECONDS = 10.0
# Communication "A" situations: 1 normal to 6 irrecoverable by technical disposition.
STATUS = {
    1: "normal",
    2: "special_watch",
    3: "substandard",
    4: "high_insolvency_risk",
    5: "irrecoverable",
    6: "irrecoverable_technical",
}
THOUSAND = Decimal(1000)
NO_DATA = "datos para la identificaci"


class MalformedAnswerError(Exception):
    pass


class BcraCentralDeudores:
    manifest = Manifest(
        name="ar_bcra_cdeu",
        version="0.1.0",
        country="ar",
        capabilities=frozenset({DEBTS, REJECTED_CHECKS}),
        input_schemes=frozenset({"ar.cuit", "ar.cuil"}),
        authority=Authority.AUTHORITATIVE,
        result_scope=ResultScope.PUBLIC,
        freshness={"decision": timedelta(hours=24), "prefill": timedelta(days=7)},
        # The API throttles by IP without publishing a quota. A tenant's burst covers one call and the
        # guard's retries of it, and stays below the connector's so one tenant cannot drain it.
        limits=Limits(rate_per_sec=6.0, tenant_rate_per_sec=3.0, max_concurrency=2),
    )

    def __init__(self, http: httpx.Client, base_url: str, probe_cuit: str) -> None:
        self._http, self._base, self._probe_cuit = http, base_url, probe_cuit

    def fetch(self, req: Request, raw_sink: RawSink) -> Result:
        scheme, value = req.identifiers[0] if len(req.identifiers) == 1 else ("", "")
        key = normalize(value) if scheme in self.manifest.input_schemes else None
        if req.capability not in self.manifest.capabilities or key is None:
            return Result(Outcome.INVALID_INPUT, error_detail="identifier does not fit the capability")
        path = f"/Deudas/{key}" if req.capability == DEBTS else f"/Deudas/ChequesRechazados/{key}"
        try:
            response = self._http.get(
                f"{self._base}{path}", timeout=budget(req.deadline, CALL_TIMEOUT_SECONDS)
            )
        except DeadlineExceededError:
            return Result(Outcome.UNAVAILABLE, error_detail="deadline_exceeded")
        except httpx.HTTPError as error:
            return Result(Outcome.UNAVAILABLE, error_detail=type(error).__name__)
        if response.status_code == 429:
            return Result(Outcome.RATE_LIMITED, error_detail="HTTP 429")
        if response.status_code >= 500:
            return Result(Outcome.UNAVAILABLE, error_detail=f"HTTP {response.status_code}")
        if response.status_code not in (200, 404):
            return Result(Outcome.PARSE_ERROR, error_detail=f"HTTP {response.status_code}")
        operation = "Deudas" if req.capability == DEBTS else "ChequesRechazados"
        snapshot = raw_sink.put(response.content, operation, "application/json")
        subject = (scheme, key)
        try:
            body = response.json()
            if response.status_code == 404:
                facts = _none_reported(req.capability, subject, body, snapshot.sha256)
            elif req.capability == DEBTS:
                facts = _debts(subject, _results(body, key), snapshot.sha256)
            else:
                facts = _rejected_checks(subject, _results(body, key), snapshot.sha256)
        except ValueError, KeyError, TypeError, AttributeError, ArithmeticError, MalformedAnswerError:
            return Result(Outcome.PARSE_ERROR, snapshots=[snapshot], error_detail="unreadable answer")
        return Result(Outcome.OK, facts=facts, snapshots=[snapshot])

    def probe(self) -> Health:
        started = time.monotonic()
        try:
            response = self._http.get(f"{self._base}/Deudas/{self._probe_cuit}", timeout=CALL_TIMEOUT_SECONDS)
        except httpx.HTTPError as error:
            return Health(False, int((time.monotonic() - started) * 1000), type(error).__name__)
        elapsed = int((time.monotonic() - started) * 1000)
        try:
            body = response.json()
            if response.status_code == 200:
                _debts(("ar.cuit", self._probe_cuit), _results(body, self._probe_cuit), "probe")
                healthy = True
            else:
                healthy = response.status_code == 404 and _no_data(body)
        except ValueError, KeyError, TypeError, AttributeError, ArithmeticError, MalformedAnswerError:
            healthy = False
        return Health(healthy, elapsed, f"HTTP {response.status_code}")

    def golden_records(self) -> Sequence[tuple[Request, Sequence[Fact]]]:
        deadline = datetime.now(UTC) + timedelta(seconds=10)
        watched, litoral, clean = (
            ("ar.cuit", "30799900021"),
            ("ar.cuit", "30799900064"),
            ("ar.cuit", "30799900048"),
        )
        return [
            (
                Request(DEBTS, [watched], "golden", deadline, "golden"),
                [
                    Fact(watched, "credit.reported", True, None),
                    Fact(
                        watched,
                        "credit.status",
                        "special_watch",
                        None,
                        {"ar.situacion": 2, "period": "202610"},
                    ),
                    Fact(watched, "credit.total_debt_ars", 9720000, None),
                    Fact(watched, "credit.max_days_late", 45, None),
                ],
            ),
            (
                Request(DEBTS, [clean], "golden", deadline, "golden"),
                [Fact(clean, "credit.reported", False, None)],
            ),
            (
                Request(REJECTED_CHECKS, [litoral], "golden", deadline, "golden"),
                [
                    Fact(litoral, "credit.rejected_checks_count", 3, None),
                    Fact(litoral, "credit.rejected_checks_unpaid", 3, None),
                ],
            ),
        ]


def _results(body: Any, key: str) -> dict[str, Any]:
    results = body["results"]
    if str(results["identificacion"]) != key:
        raise MalformedAnswerError("answer for another identification")
    return results


def _no_data(body: Any) -> bool:
    if not isinstance(body, dict):
        return False
    envelope = cast("dict[str, Any]", body)
    messages = envelope.get("errorMessages")
    if envelope.get("status") != 404 or not isinstance(messages, list):
        return False
    return any(isinstance(m, str) and NO_DATA in m for m in cast("list[Any]", messages))


def _none_reported(capability: str, subject: tuple[str, str], body: Any, sha256: str) -> list[Fact]:
    if not _no_data(body):
        raise MalformedAnswerError("404 other than the no-data answer")
    if capability == DEBTS:
        return [Fact(subject, "credit.reported", False, sha256)]
    return [
        Fact(subject, "credit.rejected_checks_count", 0, sha256),
        Fact(subject, "credit.rejected_checks_unpaid", 0, sha256),
    ]


def _debts(subject: tuple[str, str], results: dict[str, Any], sha256: str) -> list[Fact]:
    if not isinstance(results["periodos"], list):
        raise MalformedAnswerError("periodos is not a list")
    periods = cast("list[dict[str, Any]]", results["periodos"])
    if not periods:
        return [Fact(subject, "credit.reported", False, sha256)]
    latest = max(periods, key=lambda p: str(p["periodo"]))
    lenders = latest["entidades"]
    situations = [int(e["situacion"]) for e in lenders]
    if not situations or any(s not in STATUS for s in situations):
        raise MalformedAnswerError("missing or unknown situation")
    worst, period = max(situations), str(latest["periodo"])
    facts = [
        Fact(subject, "credit.reported", True, sha256),
        Fact(subject, "credit.status", STATUS[worst], sha256, {"ar.situacion": worst, "period": period}),
        Fact(
            subject,
            "credit.total_debt_ars",
            _pesos(sum((Decimal(str(e["monto"])) for e in lenders), Decimal(0))),
            sha256,
        ),
        Fact(subject, "credit.max_days_late", max(int(e["diasAtrasoPago"] or 0) for e in lenders), sha256),
    ]
    facts += [
        Fact(
            subject,
            "credit.lender",
            {
                "lender": e["entidad"],
                "status": STATUS[int(e["situacion"])],
                "amount_ars": _pesos(Decimal(str(e["monto"]))),
                "days_late": int(e["diasAtrasoPago"] or 0),
                "judicial_process": bool(e["procesoJud"]),
            },
            sha256,
            {"ar.situacion": int(e["situacion"]), "period": period},
        )
        for e in lenders
    ]
    return facts


def _rejected_checks(subject: tuple[str, str], results: dict[str, Any], sha256: str) -> list[Fact]:
    checks = [
        {
            "cause": cause["causal"],
            "lender": lender["entidad"],
            "number": detail["nroCheque"],
            "rejected_on": detail["fechaRechazo"],
            # Unlike debts, check amounts are face values in pesos.
            "amount_ars": _finite(Decimal(str(detail["monto"]))),
            "paid_on": detail["fechaPago"],
        }
        for cause in results["causales"]
        for lender in cause["entidades"]
        for detail in lender["detalle"]
    ]
    return [
        Fact(subject, "credit.rejected_checks_count", len(checks), sha256),
        Fact(subject, "credit.rejected_checks_unpaid", sum(1 for c in checks if not c["paid_on"]), sha256),
        *(Fact(subject, "credit.rejected_check", check, sha256) for check in checks),
    ]


def _finite(amount: Decimal) -> float:
    if not amount.is_finite():
        raise MalformedAnswerError("non-finite amount")
    return float(amount)


def _pesos(thousands: Decimal) -> int:
    """The API reports amounts in thousands of pesos."""
    return int(thousands * THOUSAND)
