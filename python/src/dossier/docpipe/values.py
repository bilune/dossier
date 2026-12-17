"""Reading values as Argentine documents write them, and deciding whether a quote supports a value.
Values are canonical: ISO dates, integers without separators, percentages as numbers, identifiers as
digits, identifier types, legal forms and powers as codes, text as printed."""

import re
import unicodedata
from datetime import date
from decimal import Decimal
from typing import Literal

from dossier.common import cuit as cuit_digit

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
# A numeric token is taken whole and read only when it is written the Argentine way; "1234.56"
# is no amount at all, never the prefix "123".
NUMERIC_TOKEN = re.compile(r"\d[\d.,]*\d|\d")
ARGENTINE_NUMBER = re.compile(r"(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?")
# An identifier as printed: digits, possibly grouped by dots or hyphens (90.000.001, 30-79990001-3).
IDENTIFIER = re.compile(r"(?<![\d.\-])\d+(?:[.\-]\d+)*(?![\d.\-]*\d)")
MAX_DIGITS = 18
# Longer abbreviations first: "S.A." is inside "S.A.S.".
LEGAL_FORMS = {
    "SAS": ("SOCIEDAD POR ACCIONES SIMPLIFICADA", "S.A.S."),
    "SRL": ("SOCIEDAD DE RESPONSABILIDAD LIMITADA", "S.R.L."),
    "SA": ("SOCIEDAD ANONIMA", "S.A."),
}
# The powers vocabulary and the standard wording each power is granted with.
POWERS = {
    "administracion": "actos de administración",
    "disposicion": "actos de disposición",
    "bancario": "abrir y operar cuentas bancarias",
    "judicial": "representación en juicio",
    "general_amplio": "poder general amplio",
}
ID_TYPES = ("dni", "cuit", "cuil")
# Words that, earlier in a clause, exclude the powers mentioned after them.
NEGATIONS = frozenset(
    ("NO", "NI", "SIN", "SALVO", "EXCEPTO", "EXCLUYE", "EXCLUYEN", "EXCLUIDO", "EXCLUIDOS", "EXCLUSION")
)
CLAUSE_END = re.compile(r"[;.]")
PERCENT_SIGN = re.compile(r"\s*%")
Kind = Literal["text", "date", "integer", "percentage", "cuit", "digits", "id_type", "legal_form", "power"]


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


def numbers(text: str) -> list[Decimal]:
    """Whole numbers written the Argentine way: dots group thousands, a comma marks decimals. Exact,
    and bounded so a run of digits cannot pose as an amount."""
    tokens = (t for t in NUMERIC_TOKEN.findall(text) if ARGENTINE_NUMBER.fullmatch(t))
    found = (t.replace(".", "").replace(",", ".") for t in tokens)
    return [Decimal(n) for n in found if len(n) <= MAX_DIGITS]


def integers(text: str) -> list[int]:
    return [int(n) for n in numbers(text) if n == n.to_integral_value()]


def identifiers(text: str) -> list[str]:
    """Every identifier in the text, as its digits."""
    return [digits(token) for token in IDENTIFIER.findall(text)]


def contains_words(text: str, phrase: str) -> bool:
    """Whether `phrase` occurs in `text` as whole words, case and accents aside."""
    folded = fold(phrase)
    return bool(folded) and re.search(rf"(?<!\w){re.escape(folded)}(?!\w)", fold(text)) is not None


def legal_form(text: str) -> str | None:
    folded = fold(text)
    for code, (name, abbreviation) in LEGAL_FORMS.items():
        if name in folded or abbreviation in folded:
            return code
    return None


def percentages(text: str) -> list[Decimal]:
    """The numbers followed by a percent sign."""
    tokens = (m.group() for m in NUMERIC_TOKEN.finditer(text) if PERCENT_SIGN.match(text, m.end()))
    return [n for token in tokens for n in numbers(token)]


def excluded(text: str, start: int, end: int, code: str) -> bool:
    """Whether the mention of power `code` ending at `end` is excluded: an exclusion word earlier in
    its clause ("se excluyen actos de disposición", "administración, excepto disposición") applies
    to every power after it, across line wraps and punctuation other than ; and . . A mention that
    cannot be found counts as excluded."""
    clause_start = max((m.end() for m in CLAUSE_END.finditer(text, 0, start)), default=0)
    context = fold(text[clause_start:end])
    mention = context.rfind(fold(POWERS[code]))
    return mention == -1 or bool(set(re.findall(r"\w+", context[:mention])) & NEGATIONS)


def power(text: str) -> str | None:
    return next((code for code, wording in POWERS.items() if contains_words(text, wording)), None)


def supports(kind: Kind, value: str | int | float, quote: str) -> bool:
    """Whether `quote` states `value`, read as `kind`: text as whole words, numbers and identifiers
    as whole tokens."""
    match kind:
        case "text":
            return isinstance(value, str) and contains_words(quote, value)
        case "date":
            return isinstance(value, str) and value in {d.isoformat() for d in dates(quote)}
        case "integer":
            return isinstance(value, int) and value in integers(quote)
        case "percentage":
            return not isinstance(value, str) and Decimal(str(value)) in percentages(quote)
        case "cuit" | "digits":
            return isinstance(value, str) and value in identifiers(quote)
        case "id_type":
            return isinstance(value, str) and contains_words(quote, value)
        case "legal_form":
            return isinstance(value, str) and legal_form(quote) == value
        case "power":
            return isinstance(value, str) and value in POWERS and contains_words(quote, POWERS[value])


def well_formed(kind: Kind, value: object) -> bool:
    """Whether a value has the canonical shape of its kind."""
    match kind:
        case "date":
            return isinstance(value, str) and bool(_iso(value))
        case "integer":
            return (
                isinstance(value, int) and not isinstance(value, bool) and len(str(abs(value))) <= MAX_DIGITS
            )
        case "percentage":
            return isinstance(value, int | float) and not isinstance(value, bool) and 0 <= value <= 100
        case "cuit" | "digits":
            return isinstance(value, str) and value.isdigit()
        case "id_type":
            return value in ID_TYPES
        case "legal_form":
            return isinstance(value, str) and value in LEGAL_FORMS
        case "power":
            return isinstance(value, str) and value in POWERS
        case "text":
            return isinstance(value, str) and bool(value.strip())


def _iso(value: str) -> list[date]:
    try:
        return [date.fromisoformat(value)]
    except ValueError:
        return []


def valid_cuit(value: str) -> bool:
    return cuit_digit.is_valid(value)
