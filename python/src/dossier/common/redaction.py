"""Masks Argentine identifiers in free text; the web app and the collector use the same patterns."""

import re

MASK = "****"
PATTERNS = (
    re.compile(r"\b(?:20|23|24|27|30|33|34)-?\d{8}-?\d\b"),  # CUIT / CUIL
    re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}\b"),  # DNI
)


def redact(text: str) -> str:
    for pattern in PATTERNS:
        text = pattern.sub(MASK, text)
    return text
