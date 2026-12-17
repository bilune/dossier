from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg

from dossier.common.names import HIT_THRESHOLD, block_keys, matchable, score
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
from dossier.connectors.sanctions.entries import KIND

CAPABILITY = "screening.sanctions"
# Lists change without notice; a list two refreshes old cannot clear anyone.
MAX_AGE = timedelta(hours=48)


class SanctionsList:
    """Screens a person or entity name against one mirrored list."""

    def __init__(
        self,
        connect: Callable[[], psycopg.Connection[Any]],
        source: str,
        country: str,
        golden: tuple[str, str],
    ) -> None:
        self.manifest = Manifest(
            name=source,
            version="0.1.0",
            country=country,
            capabilities=frozenset({CAPABILITY}),
            input_schemes=frozenset({"person.name", "entity.name"}),
            authority=Authority.AUTHORITATIVE,
            # The lists are public, but the screened name is the tenant's.
            result_scope=ResultScope.TENANT,
        )
        self._mirror = Mirror(connect, source, MAX_AGE)
        self._golden = golden

    def fetch(self, req: Request, raw_sink: RawSink) -> Result:
        scheme, name = req.identifiers[0] if len(req.identifiers) == 1 else ("", "")
        query_keys = block_keys(name) if scheme in self.manifest.input_schemes and matchable(name) else []
        if req.capability != CAPABILITY or not query_keys:
            return Result(Outcome.INVALID_INPUT, error_detail="identifier does not fit the capability")
        wanted = "individual" if scheme == "person.name" else "entity"
        subject, source = (scheme, name), self.manifest.name

        def answer(load: Load, records: list[dict[str, Any]]) -> list[Fact]:
            entries = {r["id"]: r for r in records if r["kind"] == wanted}
            hits: list[tuple[float, str, dict[str, Any]]] = []
            for entry in entries.values():
                best, listed = max((score(name, listed), listed) for listed in entry["names"])
                if best >= HIT_THRESHOLD:
                    hits.append((best, listed, entry))
            hits.sort(key=lambda hit: -hit[0])
            facts = [Fact(subject, "screening.sanctions_hits", len(hits), None, {"list": source})]
            facts += [
                Fact(
                    subject,
                    "screening.sanctions_hit",
                    {
                        "list": source,
                        "entry_id": entry["id"],
                        "listed_name": entry["names"][0],
                        "matched_name": listed,
                        "score": best,
                        "programs": entry["programs"],
                    },
                    None,
                    {"list": source},
                    confidence=best,
                )
                for best, listed, entry in hits
            ]
            return facts

        return self._mirror.lookup(req, KIND, query_keys, answer)

    def probe(self) -> Health:
        return self._mirror.probe()

    def golden_records(self) -> Sequence[tuple[Request, Sequence[Fact]]]:
        deadline = datetime.now(UTC) + timedelta(seconds=10)
        scheme, name = self._golden
        subject, source = (scheme, name), self.manifest.name
        return [
            (
                Request(CAPABILITY, [subject], "golden", deadline, "golden"),
                [Fact(subject, "screening.sanctions_hits", 1, None, {"list": source})],
            ),
            (
                Request(CAPABILITY, [(scheme, "NOMBRE SIN RELACION ALGUNA")], "golden", deadline, "golden"),
                [
                    Fact(
                        (scheme, "NOMBRE SIN RELACION ALGUNA"),
                        "screening.sanctions_hits",
                        0,
                        None,
                        {"list": source},
                    )
                ],
            ),
        ]


def un_sc_list(connect: Callable[[], psycopg.Connection[Any]]) -> SanctionsList:
    return SanctionsList(connect, "un_sc_list", "*", ("person.name", "Ramiro Quintana Vélez"))


def us_ofac_sdn(connect: Callable[[], psycopg.Connection[Any]]) -> SanctionsList:
    return SanctionsList(connect, "us_ofac_sdn", "*", ("entity.name", "Naviera Costa Negra SA"))


def ar_repet(connect: Callable[[], psycopg.Connection[Any]]) -> SanctionsList:
    return SanctionsList(connect, "ar_repet", "ar", ("person.name", "Bruno Matias Villegas"))
