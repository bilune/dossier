from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg

from dossier.common.cuit import normalize
from dossier.connector_sdk.contract import (
    Authority,
    Fact,
    Health,
    Manifest,
    Outcome,
    RawSink,
    Request,
    Result,
    ResultScope,
)
from dossier.connector_sdk.mirror import Load, Mirror
from dossier.connectors.ar_arca_apoc.feed import KIND, SOURCE, VERSION

CAPABILITY = "tax.apocryphal"
# The list is refreshed nightly; two missed refreshes make it too old to clear anyone.
MAX_AGE = timedelta(hours=48)


class ArcaApocrifos:
    manifest = Manifest(
        name=SOURCE,
        version=VERSION,
        country="ar",
        capabilities=frozenset({CAPABILITY}),
        input_schemes=frozenset({"ar.cuit", "ar.cuil"}),
        authority=Authority.AUTHORITATIVE,
        result_scope=ResultScope.PUBLIC,
        # No freshness windows: a local lookup is cheap, and reuse would outlive refreshes.
    )

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._mirror = Mirror(connect, SOURCE, MAX_AGE)

    def fetch(self, req: Request, raw_sink: RawSink) -> Result:
        scheme, value = req.identifiers[0] if len(req.identifiers) == 1 else ("", "")
        key = normalize(value) if scheme in self.manifest.input_schemes else None
        if req.capability != CAPABILITY or key is None:
            return Result(Outcome.INVALID_INPUT, error_detail="identifier does not fit the capability")
        subject = (scheme, key)

        def answer(load: Load, records: list[dict[str, Any]]) -> list[Fact]:
            if not records:
                return [Fact(subject, "tax.apocryphal", False, None)]
            return [
                Fact(subject, "tax.apocryphal", True, None),
                Fact(subject, "tax.apocryphal_since", min(r["published_on"] for r in records), None),
            ]

        return self._mirror.lookup(req, KIND, [key], answer)

    def probe(self) -> Health:
        return self._mirror.probe()

    def golden_records(self) -> Sequence[tuple[Request, Sequence[Fact]]]:
        deadline = datetime.now(UTC) + timedelta(seconds=10)
        listed, clear = ("ar.cuit", "30799900064"), ("ar.cuit", "30799900013")
        return [
            (
                Request(CAPABILITY, [listed], "golden", deadline, "golden"),
                [
                    Fact(listed, "tax.apocryphal", True, None),
                    Fact(listed, "tax.apocryphal_since", "2026-06-10", None),
                ],
            ),
            (
                Request(CAPABILITY, [clear], "golden", deadline, "golden"),
                [Fact(clear, "tax.apocryphal", False, None)],
            ),
        ]
