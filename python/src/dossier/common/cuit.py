"""CUIT / CUIL check digit (mod 11)."""

import re

ELEVEN_DIGITS = re.compile(r"[0-9]{11}")

WEIGHTS = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)


def check_digit(body: str) -> int | None:
    """Return the check digit for a 10-digit body, or None when the body has no valid digit."""
    remainder = 11 - sum(int(d) * w for d, w in zip(body, WEIGHTS, strict=True)) % 11
    return {11: 0, 10: None}.get(remainder, remainder)


def normalize(cuit: str) -> str | None:
    """Return the 11-digit form of a valid CUIT, hyphens removed, or None when it is invalid."""
    digits = cuit.replace("-", "")
    if ELEVEN_DIGITS.fullmatch(digits) and check_digit(digits[:10]) == int(digits[10]):
        return digits
    return None


def is_valid(cuit: str) -> bool:
    return normalize(cuit) is not None
