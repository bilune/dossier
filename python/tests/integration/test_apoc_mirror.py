from collections.abc import Callable, Iterator
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from legajo.common.settings import database_url_from_pg_env
from legajo.connector_sdk import contract_suite
from legajo.connector_sdk.contract import Outcome
from legajo.connector_sdk.contract_suite import Inject
from legajo.connector_sdk.memory_sink import MemorySink
from legajo.connector_sdk.mirror import MIRROR_EMPTY, MIRROR_STALE, refresh
from legajo.connectors.ar_arca.credentials import Credentials
from legajo.connectors.ar_arca.wsaa import WsaaClient
from legajo.connectors.ar_arca_apoc.connector import ArcaApocrifos
from legajo.connectors.ar_arca_apoc.feed import SOURCE, ApocFeed

pytestmark = pytest.mark.integration
TEST_DATABASE = database_url_from_pg_env("legajo_test")


@pytest.fixture
def conn() -> Iterator[psycopg.Connection[Any]]:
    with psycopg.connect(TEST_DATABASE, autocommit=True) as connection:
        connection.execute("DELETE FROM mirror_current")
        connection.execute("DELETE FROM mirror_loads")
        yield connection


@pytest.fixture
def feed(sim: TestClient, credentials: Credentials) -> ApocFeed:
    return ApocFeed(sim, "/arca/apoc", WsaaClient(sim, "/arca/wsaa", credentials), "30799900013")


def lookup(conn: psycopg.Connection[Any], key: tuple[str, str]) -> tuple[Outcome, dict[str, Any], str | None]:
    result = ArcaApocrifos(conn).fetch(contract_suite.request_for(ArcaApocrifos(conn), key), MemorySink("t"))
    return result.outcome, {fact.field: fact.value for fact in result.facts}, result.error_detail


def statuses(conn: psycopg.Connection[Any]) -> list[str]:
    return [row[0] for row in conn.execute("SELECT status FROM mirror_loads ORDER BY id")]


def test_apoc_passes_the_contract_suite_against_a_fresh_mirror(
    conn: psycopg.Connection[Any], feed: ApocFeed
) -> None:
    evidence = MemorySink(feed.version)
    refresh(conn, feed, evidence)
    contract_suite.check_golden_records(ArcaApocrifos(conn), evidence)
    contract_suite.check_outcome(ArcaApocrifos(conn), ("ar.cuit", "30799900063"), Outcome.INVALID_INPUT)
    assert ArcaApocrifos(conn).probe().healthy


def test_a_listed_cuil_carries_its_publication_and_source_dates(
    conn: psycopg.Connection[Any], feed: ApocFeed
) -> None:
    refresh(conn, feed, MemorySink(feed.version))
    connector = ArcaApocrifos(conn)
    result = connector.fetch(
        contract_suite.request_for(connector, ("ar.cuil", "20900000058")), MemorySink("t")
    )
    assert {f.field: f.value for f in result.facts} == {
        "tax.apocryphal": True,
        "tax.apocryphal_since": "2025-11-25",
    }
    assert all("source_date" in f.country_ext for f in result.facts)
    assert {f.snapshot_sha256 for f in result.facts} == {result.snapshots[0].sha256}


def test_a_failed_refresh_keeps_the_previous_mirror(
    conn: psycopg.Connection[Any], feed: ApocFeed, injector: Callable[[str], Inject]
) -> None:
    first = refresh(conn, feed, MemorySink(feed.version))
    for failure in ("unavailable", "malformed", "soap_fault"):
        injector("apoc")(failure, 1)
        with pytest.raises(Exception):  # noqa: B017, PT011
            refresh(conn, feed, MemorySink(feed.version))
    assert lookup(conn, ("ar.cuit", "30799900064"))[:2] == (
        Outcome.OK,
        {"tax.apocryphal": True, "tax.apocryphal_since": "2026-06-10"},
    )
    assert statuses(conn) == ["ready", "failed", "failed", "failed"]
    assert conn.execute("SELECT load_id FROM mirror_current WHERE source = %s", (SOURCE,)).fetchone() == (
        first,
    )


def test_a_refresh_swaps_and_prunes_all_but_one_previous_load(
    conn: psycopg.Connection[Any], feed: ApocFeed
) -> None:
    loads = [refresh(conn, feed, MemorySink(feed.version)) for _ in range(3)]
    assert [row[0] for row in conn.execute("SELECT id FROM mirror_loads ORDER BY id")] == loads[1:]
    assert conn.execute("SELECT count(*) FROM mirror_records WHERE load_id = %s", (loads[0],)).fetchone() == (
        0,
    )
    assert conn.execute("SELECT load_id FROM mirror_current").fetchone() == (loads[-1],)


def test_an_empty_or_stale_mirror_is_unavailable(conn: psycopg.Connection[Any], feed: ApocFeed) -> None:
    assert lookup(conn, ("ar.cuit", "30799900013")) == (Outcome.UNAVAILABLE, {}, MIRROR_EMPTY)
    assert not ArcaApocrifos(conn).probe().healthy
    refresh(conn, feed, MemorySink(feed.version))
    conn.execute("UPDATE mirror_loads SET finished_at = now() - interval '3 days'")
    assert lookup(conn, ("ar.cuit", "30799900013")) == (Outcome.UNAVAILABLE, {}, MIRROR_STALE)
    assert ArcaApocrifos(conn).probe().detail == MIRROR_STALE
