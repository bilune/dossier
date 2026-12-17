import threading
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from dossier.common.settings import database_url_from_pg_env
from dossier.connector_sdk import contract_suite, mirror
from dossier.connector_sdk.contract import Outcome, Request
from dossier.connector_sdk.contract_suite import Inject
from dossier.connector_sdk.memory_sink import MemorySink
from dossier.connector_sdk.mirror import (
    DEADLINE_EXCEEDED,
    MIRROR_EMPTY,
    MIRROR_READ_FAILED,
    MIRROR_STALE,
    Download,
    RefreshInProgressError,
    SuspiciousListError,
    refresh,
)
from dossier.connector_sdk.resilience import BREAKER_OPEN, BreakerState, Guard, MemoryState
from dossier.connectors.ar_arca.credentials import Credentials
from dossier.connectors.ar_arca.wsaa import WsaaClient
from dossier.connectors.ar_arca_apoc.connector import CAPABILITY, ArcaApocrifos
from dossier.connectors.ar_arca_apoc.feed import SOURCE, ApocFeed

pytestmark = pytest.mark.integration
TEST_DATABASE = database_url_from_pg_env("dossier_test")
LISTED = {"tax.apocryphal": True, "tax.apocryphal_since": "2026-06-10"}


def connect() -> psycopg.Connection[Any]:
    return psycopg.connect(TEST_DATABASE, autocommit=True)


@pytest.fixture
def conn() -> Iterator[psycopg.Connection[Any]]:
    with connect() as connection:
        connection.execute("DELETE FROM mirror_current")
        connection.execute("DELETE FROM mirror_loads")
        yield connection


@pytest.fixture
def feed(sim: TestClient, credentials: Credentials) -> ApocFeed:
    return ApocFeed(sim, "/arca/apoc", WsaaClient(sim, "/arca/wsaa", credentials), "30799900013")


@pytest.fixture
def apoc() -> ArcaApocrifos:
    return ArcaApocrifos(connect)


def request(key: tuple[str, str], deadline: datetime | None = None) -> Request:
    return Request(CAPABILITY, [key], "t", deadline or datetime.now(UTC) + timedelta(seconds=5), "k")


def lookup(apoc: ArcaApocrifos, key: tuple[str, str]) -> tuple[Outcome, dict[str, Any], str | None]:
    result = apoc.fetch(request(key), MemorySink("t"))
    return result.outcome, {fact.field: fact.value for fact in result.facts}, result.error_detail


def statuses(conn: psycopg.Connection[Any]) -> list[str]:
    return [row[0] for row in conn.execute("SELECT status FROM mirror_loads ORDER BY id")]


def current_load(conn: psycopg.Connection[Any]) -> int | None:
    row = conn.execute("SELECT load_id FROM mirror_current WHERE source = %s", (SOURCE,)).fetchone()
    return row[0] if row else None


def test_apoc_passes_the_contract_suite_against_a_fresh_mirror(
    conn: psycopg.Connection[Any], feed: ApocFeed, apoc: ArcaApocrifos
) -> None:
    evidence = MemorySink(feed.version)
    refresh(conn, feed, evidence)
    contract_suite.check_golden_records(apoc, evidence)
    contract_suite.check_outcome(apoc, ("ar.cuit", "30799900063"), Outcome.INVALID_INPUT)
    assert apoc.probe().healthy


def test_a_listed_cuil_carries_its_publication_and_source_dates(
    conn: psycopg.Connection[Any], feed: ApocFeed, apoc: ArcaApocrifos
) -> None:
    refresh(conn, feed, MemorySink(feed.version))
    result = apoc.fetch(request(("ar.cuil", "20900000058")), MemorySink("t"))
    assert {f.field: f.value for f in result.facts} == {
        "tax.apocryphal": True,
        "tax.apocryphal_since": "2025-11-25",
    }
    assert all("source_date" in f.country_ext for f in result.facts)
    assert {f.snapshot_sha256 for f in result.facts} == {result.snapshots[0].sha256}


def test_a_failed_download_keeps_the_previous_mirror(
    conn: psycopg.Connection[Any], feed: ApocFeed, apoc: ArcaApocrifos, injector: Callable[[str], Inject]
) -> None:
    first = refresh(conn, feed, MemorySink(feed.version))
    for failure in ("unavailable", "malformed", "soap_fault"):
        injector("apoc")(failure, 1)
        with pytest.raises(Exception):  # noqa: B017, PT011
            refresh(conn, feed, MemorySink(feed.version))
    assert lookup(apoc, ("ar.cuit", "30799900064"))[:2] == (Outcome.OK, LISTED)
    assert statuses(conn) == ["ready", "failed", "failed", "failed"]
    assert current_load(conn) == first


class EmptiedFeed(ApocFeed):
    def download(self) -> Download:
        real = super().download()
        payload = real.payload.split(b"<GetAllResult>")[0] + b"<GetAllResult></GetAllResult>"
        return Download(
            payload + real.payload.split(b"</GetAllResult>")[1],
            real.operation,
            real.content_type,
            real.source_date,
        )


def test_an_emptied_or_unexpected_list_is_refused(
    conn: psycopg.Connection[Any],
    feed: ApocFeed,
    apoc: ArcaApocrifos,
    sim: TestClient,
    credentials: Credentials,
) -> None:
    first = refresh(conn, feed, MemorySink(feed.version))
    emptied = EmptiedFeed(sim, "/arca/apoc", WsaaClient(sim, "/arca/wsaa", credentials), "30799900013")
    with pytest.raises(SuspiciousListError):
        refresh(conn, emptied, MemorySink(feed.version))
    assert current_load(conn) == first
    assert lookup(apoc, ("ar.cuit", "30799900064"))[:2] == (Outcome.OK, LISTED)


def test_a_failure_after_the_swap_rolls_the_whole_load_back(
    conn: psycopg.Connection[Any], feed: ApocFeed, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = refresh(conn, feed, MemorySink(feed.version))
    monkeypatch.setattr(mirror, "PRUNE", "SELECT 1 / 0")
    with pytest.raises(psycopg.errors.DivisionByZero):
        refresh(conn, feed, MemorySink(feed.version))
    assert current_load(conn) == first
    assert statuses(conn) == ["ready", "failed"]
    failed = conn.execute("SELECT id FROM mirror_loads WHERE status = 'failed'").fetchone()
    assert failed is not None
    assert conn.execute("SELECT count(*) FROM mirror_records WHERE load_id = %s", failed).fetchone() == (0,)


def test_refreshes_of_one_source_never_overlap(conn: psycopg.Connection[Any], feed: ApocFeed) -> None:
    started, release = threading.Event(), threading.Event()

    class SlowFeed(ApocFeed):
        def download(self) -> Download:
            started.set()
            release.wait(5)
            return super().download()

    slow = SlowFeed.__new__(SlowFeed)
    slow.__dict__.update(feed.__dict__)
    worker = threading.Thread(target=lambda: refresh(connect(), slow, MemorySink(feed.version)))
    worker.start()
    started.wait(5)
    with pytest.raises(RefreshInProgressError):
        refresh(conn, feed, MemorySink(feed.version))
    release.set()
    worker.join()
    assert statuses(conn) == ["ready"]


def test_a_refresh_swaps_and_prunes_all_but_one_previous_load(
    conn: psycopg.Connection[Any], feed: ApocFeed
) -> None:
    loads = [refresh(conn, feed, MemorySink(feed.version)) for _ in range(3)]
    assert [row[0] for row in conn.execute("SELECT id FROM mirror_loads ORDER BY id")] == loads[1:]
    assert conn.execute("SELECT count(*) FROM mirror_records WHERE load_id = %s", (loads[0],)).fetchone() == (
        0,
    )
    assert current_load(conn) == loads[-1]


def test_an_empty_or_stale_mirror_is_unavailable(
    conn: psycopg.Connection[Any], feed: ApocFeed, apoc: ArcaApocrifos
) -> None:
    assert lookup(apoc, ("ar.cuit", "30799900013")) == (Outcome.UNAVAILABLE, {}, MIRROR_EMPTY)
    assert not apoc.probe().healthy
    refresh(conn, feed, MemorySink(feed.version))
    conn.execute("UPDATE mirror_loads SET finished_at = now() - interval '3 days'")
    assert lookup(apoc, ("ar.cuit", "30799900013")) == (Outcome.UNAVAILABLE, {}, MIRROR_STALE)
    assert apoc.probe().detail == MIRROR_STALE


def test_reads_respect_the_deadline_and_survive_a_broken_connection(
    conn: psycopg.Connection[Any], feed: ApocFeed
) -> None:
    refresh(conn, feed, MemorySink(feed.version))
    backends: list[int] = []

    def tracked() -> psycopg.Connection[Any]:
        connection = connect()
        backends.append(connection.info.backend_pid)
        return connection

    apoc = ArcaApocrifos(tracked)
    past = datetime.now(UTC) - timedelta(seconds=1)
    assert (
        apoc.fetch(request(("ar.cuit", "30799900064"), past), MemorySink("t")).error_detail
        == DEADLINE_EXCEEDED
    )
    assert lookup(apoc, ("ar.cuit", "30799900064"))[:2] == (Outcome.OK, LISTED)
    conn.execute("SELECT pg_terminate_backend(%s, 5000)", (backends[-1],))
    assert lookup(apoc, ("ar.cuit", "30799900064"))[2] == MIRROR_READ_FAILED
    assert lookup(apoc, ("ar.cuit", "30799900064"))[:2] == (Outcome.OK, LISTED)


def test_the_guard_opens_on_an_unavailable_mirror_and_closes_once_it_loads(
    conn: psycopg.Connection[Any], feed: ApocFeed, apoc: ArcaApocrifos
) -> None:
    now = [datetime.now(UTC)]
    guard = Guard(MemoryState(), clock=lambda: now[0], sleep=lambda _: None)
    limits = apoc.manifest.limits
    for _ in range(limits.breaker_failures):
        assert (
            guard.call(
                apoc, request(("ar.cuit", "30799900064"), now[0] + timedelta(seconds=5)), MemorySink("t")
            ).outcome
            is Outcome.UNAVAILABLE
        )
    assert (
        guard.call(
            apoc, request(("ar.cuit", "30799900064"), now[0] + timedelta(seconds=5)), MemorySink("t")
        ).error_detail
        == BREAKER_OPEN
    )
    now[0] += limits.breaker_open_for + timedelta(seconds=1)
    assert (
        guard.call(
            apoc, request(("ar.cuit", "30799900064"), now[0] + timedelta(seconds=5)), MemorySink("t")
        ).error_detail
        == BREAKER_OPEN
    )
    refresh(conn, feed, MemorySink(feed.version))
    now[0] += limits.breaker_open_for + timedelta(seconds=1)
    assert (
        guard.call(
            apoc, request(("ar.cuit", "30799900064"), now[0] + timedelta(seconds=5)), MemorySink("t")
        ).outcome
        is Outcome.OK
    )
    assert guard.state.breaker(apoc.manifest.name).state is BreakerState.CLOSED
