from datetime import UTC, datetime


class DeadlineExceededError(Exception):
    pass


def budget(deadline: datetime, per_call_cap: float) -> float:
    """Timeout for the next call: what is left of the deadline, capped per call."""
    remaining = (deadline - datetime.now(UTC)).total_seconds()
    if remaining <= 0:
        raise DeadlineExceededError
    return min(remaining, per_call_cap)
