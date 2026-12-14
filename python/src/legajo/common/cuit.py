"""CUIT / CUIL check digit (mod 11)."""

WEIGHTS = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)


def check_digit(body: str) -> int | None:
    """Return the check digit for a 10-digit body, or None when the body has no valid digit."""
    remainder = 11 - sum(int(d) * w for d, w in zip(body, WEIGHTS, strict=True)) % 11
    return {11: 0, 10: None}.get(remainder, remainder)


def is_valid(cuit: str) -> bool:
    digits = cuit.replace("-", "")
    return len(digits) == 11 and digits.isdigit() and check_digit(digits[:10]) == int(digits[10])
