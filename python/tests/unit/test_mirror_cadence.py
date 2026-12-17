import pytest

from dossier.workers.__main__ import MIRROR_CHECK_SECONDS, next_period, refresh_mirrors_forever

PERIOD = MIRROR_CHECK_SECONDS


class Stop(Exception):
    pass


class FakeTime:
    def __init__(self, durations: list[float], fail_on: set[int]) -> None:
        self.now, self.starts = 0.0, list[float]()
        self.durations, self.fail_on = durations, fail_on

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        if len(self.starts) == len(self.durations):
            raise Stop
        self.now += seconds

    def check(self, _: str) -> None:
        index = len(self.starts)
        self.starts.append(self.now)
        self.now += self.durations[index]
        if index in self.fail_on:
            raise RuntimeError("portal down")


def test_checks_wait_one_period_then_keep_the_cadence_after_failures() -> None:
    fake = FakeTime(durations=[30, 10, 20], fail_on={1})
    with pytest.raises(Stop):
        refresh_mirrors_forever("db", clock=fake.clock, sleep=fake.sleep, check=fake.check)
    assert fake.starts == [PERIOD, 2 * PERIOD, 3 * PERIOD]


def test_an_overrunning_check_skips_the_periods_it_missed() -> None:
    fake = FakeTime(durations=[3.2 * PERIOD, 1, 1], fail_on=set())
    with pytest.raises(Stop):
        refresh_mirrors_forever("db", clock=fake.clock, sleep=fake.sleep, check=fake.check)
    assert fake.starts == [PERIOD, 5 * PERIOD, 6 * PERIOD]


@pytest.mark.parametrize(("now", "expected"), [(0.0, 300.0), (299.0, 300.0), (300.0, 600.0), (950.0, 1200.0)])
def test_next_period_is_the_first_tick_ahead(now: float, expected: float) -> None:
    assert next_period(0.0, now, 300.0) == expected
