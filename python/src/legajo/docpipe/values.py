"""Reading values as Argentine documents write them, and deciding whether a quote supports a value.
Values are canonical: ISO dates, integers without separators, identifiers as digits, legal forms as
codes, text in upper case."""

import re
import unicodedata
from datetime import date

from legajo.common import cuit as cuit_digit

MONTHS = {
    m: n
    for n, names in enumerate(
        (
            ("enero", "ene"),
            ("febrero", "feb"),
            ("marzo", "mar"),
            ("abril", "abr"),
            ("mayo", "may"),
            ("junio", "jun"),
            ("julio", "jul"),
            ("agosto", "ago"),
            ("septiembre", "sep", "setiembre"),
            ("octubre", "oct"),
            ("noviembre", "nov"),
            ("diciembre", "dic"),
        ),
        start=1,
    )
    for m in names
}
SLASH_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
# "14 de marzo de 2025", "14 MAR 2025" and the deed style "14 dias del mes de marzo de 2025".
WORD_DATE = re.compile(r"\b(\d{1,2})\s+(?:dias del mes\s+)?(?:de\s+)?([a-z]+)\s+(?:de\s+)?(\d{4})\b")
NUMBER = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?")
# Longer abbreviations first: "S.A." is inside "S.A.S.".
LEGAL_FORMS = {
    "SAS": ("SOCIEDAD POR ACCIONES SIMPLIFICADA", "S.A.S."),
    "SRL": ("SOCIEDAD DE RESPONSABILIDAD LIMITADA", "S.R.L."),
    "SA": ("SOCIEDAD ANONIMA", "S.A."),
}
KINDS = ("text", "date", "integer", "number", "cuit", "digits", "legal_form")


def fold(text: str) -> str:
    """Upper case without accents, whitespace collapsed: how text values compare."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(plain.upper().split())


def digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def dates(text: str) -> list[date]:
    found: list[date] = []
    lowered = " ".join(text.lower().split())
    for day, month, year in SLASH_DATE.findall(lowered):
        found += _date(int(year), int(month), int(day))
    for day, month, year in WORD_DATE.findall(fold(lowered).lower()):
        if month in MONTHS:
            found += _date(int(year), MONTHS[month], int(day))
    return found


def _date(year: int, month: int, day: int) -> list[date]:
    try:
        return [date(year, month, day)]
    except ValueError:
        return []


def numbers(text: str) -> list[float]:
    """Numbers written the Argentine way: dots group thousands, a comma marks decimals."""
    return [float(n.replace(".", "").replace(",", ".")) for n in NUMBER.findall(text)]


def legal_form(text: str) -> str | None:
    folded = fold(text)
    for code, (name, abbreviation) in LEGAL_FORMS.items():
        if name in folded or abbreviation in folded:
            return code
    return None


def supports(kind: str, value: str | float, quote: str) -> bool:
    """Whether `quote` states `value`, read as `kind`."""
    match kind:
        case "text":
            return isinstance(value, str) and bool(value.strip()) and fold(value) in fold(quote)
        case "date":
            return isinstance(value, str) and value in {d.isoformat() for d in dates(quote)}
        case "integer" | "number":
            return not isinstance(value, str) and float(value) in numbers(quote)
        case "cuit" | "digits":
            return isinstance(value, str) and value.isdigit() and value in digits(quote)
        case "legal_form":
            return isinstance(value, str) and legal_form(quote) == value
        case _:
            raise ValueError(f"unknown kind {kind!r}")


def well_formed(kind: str, value: str | float) -> bool:
    """Whether a value has the canonical shape of its kind."""
    match kind:
        case "date":
            return isinstance(value, str) and bool(_iso(value))
        case "integer":
            return isinstance(value, int) and not isinstance(value, bool)
        case "number":
            return isinstance(value, int | float) and not isinstance(value, bool)
        case "cuit" | "digits":
            return isinstance(value, str) and value.isdigit()
        case "legal_form":
            return value in LEGAL_FORMS
        case _:
            return isinstance(value, str)


def _iso(value: str) -> list[date]:
    try:
        return [date.fromisoformat(value)]
    except ValueError:
        return []


def valid_cuit(value: str) -> bool:
    return cuit_digit.is_valid(value)
