from collections.abc import Iterable, Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import psycopg
import pytest

from dossier.common.settings import database_url_from_pg_env
from dossier.connector_sdk.contract import RawSink
from dossier.connector_sdk.memory_sink import MemorySink
from dossier.connector_sdk.mirror import Download, Feed, Record
from dossier.connectors.ar_rns.feed import SOURCE as RNS
from dossier.workers.mirrors import REFRESH_EVERY, build_feeds, refresh_due

pytestmark = pytest.mark.integration
TEST_DATABASE = database_url_from_pg_env("dossier_test")


class CountingFeed:
    source, version = RNS, "1"

    def __init__(self, fail: bool = False) -> None:
        self.downloads, self.fail = 0, fail

    def download(self) -> Download:
        self.downloads += 1
        if self.fail:
            raise RuntimeError("portal down")
        return Download(b"cuit\n30799900021\n", "dataset", "text/csv", date(2026, 11, 20))

    def parse(self, download: Download) -> Iterable[Record]:
        return [Record("registration", "30799900021", {"cuit": "30799900021"})]


@pytest.fixture
def conn() -> Iterator[psycopg.Connection[Any]]:
    with psycopg.connect(TEST_DATABASE, autocommit=True) as connection:
        connection.execute("DELETE FROM mirror_current")
        connection.execute("DELETE FROM mirror_loads")
        yield connection


def sinks(feed: Feed) -> RawSink:
    return MemorySink(feed.source)


def run(conn: psycopg.Connection[Any], feed: CountingFeed, at: datetime) -> list[str]:
    return list(refresh_due(conn, {RNS: lambda: feed}, sinks, now=lambda: at))


def current_load(conn: psycopg.Connection[Any]) -> int | None:
    row = conn.execute("SELECT load_id FROM mirror_current WHERE source = %s", (RNS,)).fetchone()
    return None if row is None else row[0]


def test_a_missing_mirror_is_refreshed_and_a_fresh_one_is_left_alone(conn: psycopg.Connection[Any]) -> None:
    feed = CountingFeed()
    now = datetime.now(UTC)
    assert run(conn, feed, now) == [RNS]
    assert run(conn, feed, now + REFRESH_EVERY[RNS] - timedelta(minutes=1)) == []
    assert feed.downloads == 1


def test_a_mirror_older_than_its_interval_is_refreshed(conn: psycopg.Connection[Any]) -> None:
    feed = CountingFeed()
    now = datetime.now(UTC)
    run(conn, feed, now)
    first = current_load(conn)
    assert run(conn, feed, now + REFRESH_EVERY[RNS] + timedelta(minutes=1)) == [RNS]
    assert current_load(conn) != first


def test_a_failed_refresh_keeps_the_load_and_is_retried(conn: psycopg.Connection[Any]) -> None:
    now = datetime.now(UTC)
    run(conn, CountingFeed(), now)
    loaded = current_load(conn)
    later = now + REFRESH_EVERY[RNS] + timedelta(minutes=1)
    failing = CountingFeed(fail=True)
    assert run(conn, failing, later) == []
    assert current_load(conn) == loaded
    assert run(conn, failing, later + timedelta(minutes=5)) == []
    assert failing.downloads == 2


def test_every_feed_refreshes_at_a_quarter_of_its_maximum_age() -> None:
    with httpx.Client() as http:
        assert set(REFRESH_EVERY) == set(build_feeds(http))
    assert REFRESH_EVERY["ar_rns"] == REFRESH_EVERY["ar_igj"] == timedelta(hours=42)
    assert {REFRESH_EVERY[s] for s in ("ar_arca_apoc", "un_sc_list", "us_ofac_sdn", "ar_repet")} == {
        timedelta(hours=12)
    }
