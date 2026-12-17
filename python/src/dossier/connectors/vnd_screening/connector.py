import math
import time
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import httpx

from dossier.common.names import HIT_THRESHOLD, matchable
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

PEP = "screening.pep"
ADVERSE_MEDIA = "screening.adverse_media"
DATASET = {PEP: "pep", ADVERSE_MEDIA: "adverse_media"}
CALL_TIMEOUT_SECONDS = 10.0
# Vendors and registries disagree by a year when only part of a birth date is known.
BIRTH_YEAR_TOLERANCE = 1
PROBE_NAME = "Nombre De Prueba"


class MalformedAnswerError(Exception):
    pass


class VendorScreening:
    manifest = Manifest(
        name="vnd_screening",
        version="0.1.0",
        country="*",
        capabilities=frozenset({PEP, ADVERSE_MEDIA}),
        input_schemes=frozenset({"person.name", "ar.dni", "person.birth_year"}),
        authority=Authority.CORROBORATING,
        # Bought under the tenant's own contract, about a name the tenant supplied (ADR 0003).
        result_scope=ResultScope.TENANT,
        limits=Limits(rate_per_sec=10.0, tenant_rate_per_sec=5.0, max_concurrency=4),
    )

    def __init__(self, http: httpx.Client, base_url: str, api_key: str) -> None:
        self._http, self._base, self._api_key = http, base_url, api_key

    def fetch(self, req: Request, raw_sink: RawSink) -> Result:
        query = _query(req)
        if req.capability not in self.manifest.capabilities or query is None:
            return Result(Outcome.INVALID_INPUT, error_detail="identifier does not fit the capability")
        try:
            response = self._search(query, req.capability, budget(req.deadline, CALL_TIMEOUT_SECONDS))
        except DeadlineExceededError:
            return Result(Outcome.UNAVAILABLE, error_detail="deadline_exceeded")
        except httpx.HTTPError as error:
            return Result(Outcome.UNAVAILABLE, error_detail=type(error).__name__)
        if response.status_code == 429:
            return Result(Outcome.RATE_LIMITED, error_detail="HTTP 429")
        if response.status_code in (401, 403) or response.status_code >= 500:
            return Result(Outcome.UNAVAILABLE, error_detail=f"HTTP {response.status_code}")
        if response.status_code != 200:
            return Result(Outcome.PARSE_ERROR, error_detail=f"HTTP {response.status_code}")
        snapshot = raw_sink.put(response.content, "search", "application/json")
        try:
            facts = _facts(req.capability, req.identifiers[0], query, response.json(), snapshot.sha256)
        except ValueError, KeyError, TypeError, AttributeError, OverflowError, MalformedAnswerError:
            return Result(Outcome.PARSE_ERROR, snapshots=[snapshot], error_detail="unreadable answer")
        return Result(Outcome.OK, facts=facts, snapshots=[snapshot])

    def probe(self) -> Health:
        started = time.monotonic()
        try:
            response = self._search({"name": PROBE_NAME}, PEP, CALL_TIMEOUT_SECONDS)
        except httpx.HTTPError as error:
            return Health(False, int((time.monotonic() - started) * 1000), type(error).__name__)
        elapsed = int((time.monotonic() - started) * 1000)
        try:
            healthy = response.status_code == 200 and isinstance(response.json()["candidates"], list)
        except ValueError, KeyError, TypeError:
            healthy = False
        return Health(healthy, elapsed, f"HTTP {response.status_code}")

    def golden_records(self) -> Sequence[tuple[Request, Sequence[Fact]]]:
        deadline = datetime.now(UTC) + timedelta(seconds=10)
        pep, media, clean = (
            ("person.name", "Carlos Alberto Ferreyra"),
            ("person.name", "Ramón Esteban Acosta"),
            ("person.name", "Nombre Sin Relacion"),
        )
        return [
            (
                Request(PEP, [pep, ("ar.dni", "90001022")], "golden", deadline, "golden"),
                [
                    Fact(pep, "screening.pep_hits", 1, None),
                    Fact(
                        pep,
                        "screening.pep_match",
                        {
                            "vendor_id": "P-1002",
                            "name": "Carlos Alberto Ferreyra",
                            "score": 1.0,
                            "category": "legislator",
                            "position": "Diputado nacional",
                            "since": "2021-12-10",
                            "until": None,
                        },
                        None,
                    ),
                ],
            ),
            (
                Request(PEP, [clean], "golden", deadline, "golden"),
                [Fact(clean, "screening.pep_hits", 0, None)],
            ),
            (
                Request(ADVERSE_MEDIA, [media], "golden", deadline, "golden"),
                [Fact(media, "screening.adverse_media_hits", 2, None)],
            ),
        ]

    def _search(self, query: dict[str, Any], capability: str, timeout: float) -> httpx.Response:
        return self._http.post(
            f"{self._base}/search",
            json={**query, "datasets": [DATASET[capability]]},
            headers={"X-Api-Key": self._api_key},
            timeout=timeout,
        )


def _query(req: Request) -> dict[str, Any] | None:
    """The name, and the DNI or birth year that narrow it down; None when the identifiers do not fit,
    including a name with nothing to match on and two different values for one refinement."""
    if not req.identifiers or req.identifiers[0][0] != "person.name" or not matchable(req.identifiers[0][1]):
        return None
    query: dict[str, Any] = {"name": req.identifiers[0][1]}
    for scheme, value in req.identifiers[1:]:
        if scheme == "ar.dni" and value.isascii() and value.isdigit() and 7 <= len(value) <= 8:
            key, parsed = "dni", value
        elif scheme == "person.birth_year" and value.isascii() and value.isdigit() and len(value) == 4:
            key, parsed = "birth_year", int(value)
        else:
            return None
        if query.setdefault(key, parsed) != parsed:
            return None
    return query


def _contradicts(query: dict[str, Any], candidate: dict[str, Any]) -> bool:
    dni, year = candidate.get("dni"), candidate.get("birth_year")
    if "dni" in query and dni is not None and str(dni) != query["dni"]:
        return True
    return (
        "birth_year" in query
        and year is not None
        and abs(int(year) - query["birth_year"]) > BIRTH_YEAR_TOLERANCE
    )


def _score(candidate: dict[str, Any]) -> float:
    value = float(candidate["score"])
    if not (math.isfinite(value) and 0 <= value <= 1):
        raise MalformedAnswerError("score outside [0, 1]")
    return value


def _facts(
    capability: str, subject: tuple[str, str], query: dict[str, Any], body: Any, sha256: str
) -> list[Fact]:
    raw = body["candidates"]
    if not isinstance(raw, list):
        raise MalformedAnswerError("candidates is not a list")
    candidates = cast("list[dict[str, Any]]", raw)
    dataset = DATASET[capability]
    hits = [
        c
        for c in candidates
        if c["dataset"] == dataset and _score(c) >= HIT_THRESHOLD and not _contradicts(query, c)
    ]
    if capability == PEP:
        matches = [
            Fact(
                subject,
                "screening.pep_match",
                {
                    "vendor_id": str(c["id"]),
                    "name": str(c["name"]),
                    "score": float(c["score"]),
                    "category": str(c["details"]["category"]),
                    "position": c["details"].get("position"),
                    "since": c["details"].get("since"),
                    "until": c["details"].get("until"),
                },
                sha256,
                confidence=float(c["score"]),
            )
            for c in hits
        ]
        return [Fact(subject, "screening.pep_hits", len(matches), sha256), *matches]
    articles = [
        Fact(
            subject,
            "screening.adverse_media_hit",
            {
                "vendor_id": str(c["id"]),
                "name": str(c["name"]),
                "score": float(c["score"]),
                "headline": str(c["details"]["headline"]),
                "outlet": str(c["details"]["outlet"]),
                "published": str(c["details"]["published"]),
                "topics": [str(t) for t in c["details"]["topics"]],
            },
            sha256,
            confidence=float(c["score"]),
        )
        for c in hits
    ]
    return [Fact(subject, "screening.adverse_media_hits", len(articles), sha256), *articles]
