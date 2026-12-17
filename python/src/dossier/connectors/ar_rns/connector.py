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
from dossier.connectors.ar_rns.feed import KIND, SOURCE, VERSION

CAPABILITY = "entity.registration"
# Refreshed nightly from a bimonthly dataset: a week of failed refreshes still serves the same data.
MAX_AGE = timedelta(days=7)
ADDRESS_PARTS = ("calle", "localidad", "provincia", "cp")


class RegistroNacionalSociedades:
    manifest = Manifest(
        name=SOURCE,
        version=VERSION,
        country="ar",
        capabilities=frozenset({CAPABILITY}),
        input_schemes=frozenset({"ar.cuit"}),
        authority=Authority.CORROBORATING,
        result_scope=ResultScope.PUBLIC,
    )

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._mirror = Mirror(connect, SOURCE, MAX_AGE)

    def fetch(self, req: Request, raw_sink: RawSink) -> Result:
        scheme, value = req.identifiers[0] if len(req.identifiers) == 1 else ("", "")
        cuit = normalize(value) if scheme == "ar.cuit" else None
        if req.capability != CAPABILITY or cuit is None:
            return Result(Outcome.INVALID_INPUT, error_detail="identifier does not fit the capability")
        subject = ("ar.cuit", cuit)

        def answer(load: Load, records: list[dict[str, Any]]) -> list[Fact] | None:
            if not records:
                return None
            row = records[0]
            facts = [
                Fact(subject, "entity.legal_name", row["razon_social"], None),
                Fact(subject, "entity.type", row["tipo_societario"], None),
                Fact(subject, "entity.fiscal_address", _address(row, "dom_fiscal"), None),
                Fact(
                    subject,
                    "entity.fiscal_address_status",
                    _address_status(row["dom_fiscal_estado_domicilio"]),
                    None,
                    {"ar.estado_domicilio": row["dom_fiscal_estado_domicilio"]},
                ),
                Fact(subject, "entity.legal_address", _address(row, "dom_legal"), None),
            ]
            if incorporated := row.get("fecha_hora_contrato_social", "")[:10]:
                facts.append(Fact(subject, "entity.incorporated_on", incorporated, None))
            if number := row.get("numero_inscripcion"):
                facts.append(Fact(subject, "entity.registration_number", number, None))
            return facts

        return self._mirror.lookup(req, KIND, [cuit], answer)

    def probe(self) -> Health:
        return self._mirror.probe()

    def golden_records(self) -> Sequence[tuple[Request, Sequence[Fact]]]:
        deadline = datetime.now(UTC) + timedelta(seconds=10)
        company = ("ar.cuit", "30799900064")
        return [
            (
                Request(CAPABILITY, [company], "golden", deadline, "golden"),
                [
                    Fact(company, "entity.legal_name", "LITORAL FACTURACION S.A.", None),
                    Fact(company, "entity.type", "SOCIEDAD ANONIMA", None),
                    Fact(company, "entity.incorporated_on", "2024-12-03", None),
                    Fact(
                        company,
                        "entity.fiscal_address_status",
                        "unknown_address",
                        None,
                        {"ar.estado_domicilio": "INEXISTENTE - DESCONOCIDO", "source_date": "2026-11-20"},
                    ),
                ],
            )
        ]


def _address(row: dict[str, str], prefix: str) -> dict[str, str]:
    return {part: row.get(f"{prefix}_{part}", "") for part in ADDRESS_PARTS}


def _address_status(estado: str) -> str:
    if estado == "CONFIRMADO":
        return "confirmed"
    if estado.startswith("INEXISTENTE"):
        return "unknown_address"
    return "unconfirmed"
