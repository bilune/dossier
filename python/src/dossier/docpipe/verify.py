"""The grounding verifier: a model's answer becomes a field only when its quote is on the cited page
and states the value. Nothing the model says is passed on without that check."""

import re
from typing import Any, cast

from dossier.contracts.document_extraction import ExtractedField
from dossier.docpipe import values

ABSENT = ExtractedField(status="absent", value=None, page=None, start=None, end=None, reason=None)


def locate(quote: str, text: str) -> tuple[int, int] | None:
    """The span of `quote` in `text`, ignoring differences in whitespace (line wrapping). The quote
    must not be clipped out of a longer word or number ("ACTIVO" in "INACTIVO", "2.000" in "2.000,50")."""
    words = quote.split()
    if not words:
        return None
    body = r"\s+".join(re.escape(w) for w in words)
    match = re.search(rf"(?<!\w)(?<!\d[.,]){body}(?!\w)(?![.,]\d)", text)
    return (match.start(), match.end()) if match else None


def rejected(reason: str, page: int | None = None) -> ExtractedField:
    return ExtractedField.model_validate(
        {"status": "rejected", "value": None, "page": page, "start": None, "end": None, "reason": reason}
    )


def ground(kind: values.Kind, answer: Any, pages: list[str]) -> ExtractedField:
    """Checks one answer `{value, page, quote}` against the document's page texts."""
    if not isinstance(answer, dict) or answer.get("value") is None:  # pyright: ignore[reportUnknownMemberType]
        return ABSENT
    value, page, quote = answer.get("value"), answer.get("page"), answer.get("quote")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if (
        isinstance(page, bool)
        or not isinstance(page, int)
        or not 1 <= page <= len(pages)
        or not isinstance(quote, str)
        or not values.well_formed(kind, cast(object, value))
    ):
        return rejected("invalid_value")
    span = locate(quote, pages[page - 1])
    if span is None:
        return rejected("quote_not_found", page)
    stated = cast(str | int | float, value)
    if not values.supports(kind, stated, quote):
        return rejected("not_in_quote", page)
    if kind == "power" and values.excluded(pages[page - 1], span[0], span[1], str(stated)):
        return rejected("not_in_quote", page)
    if kind == "cuit" and not values.valid_cuit(str(stated)):
        return rejected("invalid_check_digit", page)
    return ExtractedField(status="grounded", value=stated, page=page, start=span[0], end=span[1], reason=None)


def ground_group(kinds: dict[str, values.Kind], answers: Any, pages: list[str]) -> dict[str, ExtractedField]:
    group: dict[str, Any] = answers if isinstance(answers, dict) else {}  # pyright: ignore[reportUnknownVariableType]
    fields = {name: ground(kind, group.get(name), pages) for name, kind in kinds.items()}
    return _typed_identifier(fields)


def _typed_identifier(fields: dict[str, ExtractedField]) -> dict[str, ExtractedField]:
    """An `id` whose grounded `id_type` is a CUIT or CUIL must pass the mod-11 check like any CUIT."""
    kind, identifier = fields.get("id_type"), fields.get("id")
    if (
        kind is not None
        and identifier is not None
        and kind.status == identifier.status == "grounded"
        and kind.value in ("cuit", "cuil")
        and not values.valid_cuit(str(identifier.value))
    ):
        return fields | {"id": rejected("invalid_check_digit", identifier.page)}
    return fields
