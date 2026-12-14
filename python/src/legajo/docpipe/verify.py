"""The grounding verifier: a model's answer becomes a field only when its quote is on the cited page
and states the value. Nothing the model says is passed on without that check."""

import re
from typing import Any

from legajo.contracts.document_extraction import ExtractedField
from legajo.docpipe import values

ABSENT = ExtractedField(status="absent", value=None, page=None, start=None, end=None, reason=None)


def locate(quote: str, text: str) -> tuple[int, int] | None:
    """The span of `quote` in `text`, ignoring differences in whitespace (line wrapping)."""
    words = quote.split()
    if not words:
        return None
    match = re.search(r"\s+".join(re.escape(w) for w in words), text)
    return (match.start(), match.end()) if match else None


def rejected(reason: str, page: int | None = None) -> ExtractedField:
    return ExtractedField.model_validate(
        {"status": "rejected", "value": None, "page": page, "start": None, "end": None, "reason": reason}
    )


def ground(kind: str, answer: Any, pages: list[str]) -> ExtractedField:
    """Checks one answer `{value, page, quote}` against the document's page texts."""
    if not isinstance(answer, dict) or answer.get("value") is None:  # pyright: ignore[reportUnknownMemberType]
        return ABSENT
    value, page, quote = answer.get("value"), answer.get("page"), answer.get("quote")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if (
        isinstance(page, bool)
        or not isinstance(page, int)
        or not 1 <= page <= len(pages)
        or not isinstance(quote, str)
        or not isinstance(value, str | int | float)
        or not values.well_formed(kind, value)
    ):
        return rejected("invalid_value")
    span = locate(quote, pages[page - 1])
    if span is None:
        return rejected("quote_not_found", page)
    if not values.supports(kind, value, quote):
        return rejected("not_in_quote", page)
    if kind == "cuit" and not values.valid_cuit(value):  # pyright: ignore[reportArgumentType]
        return rejected("invalid_check_digit", page)
    return ExtractedField(status="grounded", value=value, page=page, start=span[0], end=span[1], reason=None)


def ground_group(kinds: dict[str, str], answers: Any, pages: list[str]) -> dict[str, ExtractedField]:
    group: dict[str, Any] = answers if isinstance(answers, dict) else {}  # pyright: ignore[reportUnknownVariableType]
    return {name: ground(kind, group.get(name), pages) for name, kind in kinds.items()}
