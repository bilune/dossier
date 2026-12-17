import re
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
from dossier.connectors.ar_igj.feed import ENTITY, OFFICER, SOURCE, VERSION

OFFICERS = "entity.officers"
ROLES = "person.roles"
# Refreshed nightly from a semestral dataset: a week of failed refreshes still serves the same data.
MAX_AGE = timedelta(days=7)
DNI = re.compile(r"[0-9]{7,8}")


class InspeccionGeneralJusticia:
    manifest = Manifest(
        name=SOURCE,
        version=VERSION,
        country="ar",
        capabilities=frozenset({OFFICERS, ROLES}),
        input_schemes=frozenset({"ar.cuit", "ar.dni"}),
        authority=Authority.AUTHORITATIVE,
        result_scope=ResultScope.PUBLIC,
    )

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._mirror = Mirror(connect, SOURCE, MAX_AGE)

    def fetch(self, req: Request, raw_sink: RawSink) -> Result:
        scheme, value = req.identifiers[0] if len(req.identifiers) == 1 else ("", "")
        if req.capability == OFFICERS and scheme == "ar.cuit" and (cuit := normalize(value)):
            return self._mirror.lookup(req, ENTITY, [cuit], _officers(("ar.cuit", cuit)))
        if req.capability == ROLES and scheme == "ar.dni" and DNI.fullmatch(value):
            return self._mirror.lookup(req, OFFICER, [value], _roles(("ar.dni", value)))
        return Result(Outcome.INVALID_INPUT, error_detail="identifier does not fit the capability")

    def probe(self) -> Health:
        return self._mirror.probe()

    def golden_records(self) -> Sequence[tuple[Request, Sequence[Fact]]]:
        deadline = datetime.now(UTC) + timedelta(seconds=10)
        company, person = ("ar.cuit", "30799900013"), ("ar.dni", "90000001")
        pereyra = {"name": "PEREYRA JUAN CARLOS", "role": "SOCIO GERENTE", "document_type": "DNI"}
        return [
            (
                Request(OFFICERS, [company], "golden", deadline, "golden"),
                [
                    Fact(company, "entity.officer", {**pereyra, "document_number": "90000001"}, None),
                    Fact(
                        company,
                        "entity.officer",
                        {
                            "name": "GOMEZ MARIA LAURA",
                            "role": "SOCIO GERENTE",
                            "document_type": "DNI",
                            "document_number": "90000002",
                        },
                        None,
                    ),
                ],
            ),
            (
                Request(ROLES, [person], "golden", deadline, "golden"),
                [
                    Fact(
                        person,
                        "person.role",
                        {
                            "company_cuit": "30799900013",
                            "company_name": "PAMPA SUR LOGISTICA S.R.L.",
                            "roles": ["SOCIO GERENTE"],
                        },
                        None,
                    ),
                    Fact(
                        person,
                        "person.role",
                        {
                            "company_cuit": "30799900021",
                            "company_name": "RIO CLARO ALIMENTOS S.A.",
                            "roles": ["DIRECTOR TITULAR"],
                        },
                        None,
                    ),
                ],
            ),
        ]


def _officers(subject: tuple[str, str]) -> Callable[[Load, list[dict[str, Any]]], list[Fact] | None]:
    def answer(load: Load, records: list[dict[str, Any]]) -> list[Fact] | None:
        if not records:
            return None
        entity = records[0]
        facts = [Fact(subject, "entity.igj_correlativo", entity["correlativo"], None)]
        facts += [Fact(subject, "entity.officer", officer, None) for officer in entity["officers"]]
        return facts

    return answer


def _roles(subject: tuple[str, str]) -> Callable[[Load, list[dict[str, Any]]], list[Fact] | None]:
    def answer(load: Load, records: list[dict[str, Any]]) -> list[Fact] | None:
        if not records:
            return None
        return [
            Fact(
                subject,
                "person.role",
                {
                    "company_cuit": r["company"]["cuit"],
                    "company_name": r["company"]["name"],
                    "roles": r["roles"],
                },
                None,
            )
            for r in records
        ]

    return answer
