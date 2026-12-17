from dossier.sim.control import Control, Failure


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_a_timed_outage_recovers() -> None:
    clock = Clock()
    control = Control(clock)
    control.inject("constancia", Failure.UNAVAILABLE, count=None, seconds=60)
    assert [control.take("constancia") for _ in range(3)] == [Failure.UNAVAILABLE] * 3
    clock.now = 60
    assert control.take("constancia") is None


def test_an_open_ended_outage_lasts_until_cleared() -> None:
    control = Control(Clock())
    control.inject("constancia", Failure.SOAP_FAULT, count=None, seconds=None)
    assert [control.take("constancia") for _ in range(100)] == [Failure.SOAP_FAULT] * 100
    control.clear("constancia")
    assert control.take("constancia") is None


def test_a_counted_failure_runs_out() -> None:
    control = Control(Clock())
    control.inject("constancia", Failure.MALFORMED, count=1, seconds=None)
    assert [control.take("constancia"), control.take("constancia")] == [Failure.MALFORMED, None]
