"""Argentine validators over grounded fields: they never change a value, they report findings."""

from datetime import date
from decimal import Decimal
from typing import cast

from dossier.common.dni import DniBarcode
from dossier.contracts.document_extraction import ExtractedField, Finding
from dossier.docpipe import values

Fields = dict[str, ExtractedField]


def finding(code: str, field: str | None, message: str) -> Finding:
    return Finding.model_validate({"code": code, "field": field, "message": message})


def grounded(fields: Fields, name: str) -> str | int | float | None:
    field = fields.get(name)
    return field.value if field is not None and field.status == "grounded" else None


def dni_barcode(fields: Fields, barcode: DniBarcode | None) -> list[Finding]:
    """The barcode is a deterministic second reading of the front: every grounded field must agree."""
    if barcode is None:
        return [
            finding("barcode_unreadable", None, "The DNI barcode could not be read; upload a sharper image.")
        ]
    expected = {
        "procedure_number": barcode.procedure_number,
        "last_name": barcode.last_name,
        "first_name": barcode.first_name,
        "sex": barcode.sex,
        "document_number": barcode.document_number,
        "copy": barcode.copy,
        "birth_date": barcode.birth_date.isoformat(),
        "issued_on": barcode.issued_on.isoformat(),
    }
    return [
        finding("barcode_mismatch", name, f"The DNI text and its barcode disagree on {name}.")
        for name, coded in expected.items()
        if (read := grounded(fields, name)) is not None and values.fold(str(read)) != values.fold(coded)
    ]


def acta_mandates(officers: list[Fields], as_of: date) -> list[Finding]:
    findings: list[Finding] = []
    for index, officer in enumerate(officers):
        start, end = grounded(officer, "mandate_start"), grounded(officer, "mandate_end")
        field = f"officers[{index}].mandate_end"
        if isinstance(start, str) and isinstance(end, str) and start >= end:
            findings.append(finding("mandate_order", field, "The mandate does not start before it ends."))
        if isinstance(end, str) and date.fromisoformat(end) < as_of:
            findings.append(
                finding("mandate_expired", field, f"The mandate ended on {end}; send the current acta.")
            )
    return findings


def estatuto_capital(fields: Fields) -> list[Finding]:
    capital, shares, par = (grounded(fields, n) for n in ("capital_amount", "share_count", "par_value"))
    if (
        isinstance(capital, int)
        and isinstance(shares, int)
        and isinstance(par, int)
        and capital != shares * par
    ):
        return [
            finding("capital_mismatch", "capital_amount", "The capital differs from shares times par value.")
        ]
    return []


def shareholdings(fields: Fields, holders: list[Fields]) -> list[Finding]:
    """The holders must account for every share: percentages summing to 100% and shares to the total
    issued. Holdings that cannot all be read cannot vouch for that either."""
    percentages = [grounded(h, "percentage") for h in holders]
    shares = [grounded(h, "shares") for h in holders]
    total = grounded(fields, "total_shares")
    readable = (
        bool(holders)
        and isinstance(total, int)
        and all(isinstance(p, int | float) for p in percentages)
        and all(isinstance(s, int) for s in shares)
    )
    if not readable:
        message = "The holdings could not all be read, so they cannot be shown to cover every share."
        return [finding("shareholding_gap", "holders", message)]
    percent = sum(Decimal(str(p)) for p in percentages)
    held = sum(cast(list[int], shares))
    if percent != 100 or held != total:
        message = f"The holders account for {percent}% and {held} of {total} shares."
        return [finding("shareholding_gap", "holders", message)]
    return []


def poder_validity(fields: Fields, as_of: date) -> list[Finding]:
    """A poder without `valid_until` was granted for an indefinite term."""
    valid_until = grounded(fields, "valid_until")
    if isinstance(valid_until, str) and date.fromisoformat(valid_until) < as_of:
        message = f"The poder was valid until {valid_until}; send a current one."
        return [finding("poder_expired", "valid_until", message)]
    return []
