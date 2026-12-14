from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from legajo.common.settings import database_url_from_pg_env
from legajo.connector_sdk import contract_suite
from legajo.connector_sdk.contract import Connector, Fact, Outcome, Request
from legajo.connector_sdk.contract_suite import Inject
from legajo.connector_sdk.memory_sink import MemorySink
from legajo.connector_sdk.mirror import Feed, refresh
from legajo.connector_sdk.resilience import Guard, MemoryState
from legajo.connectors.sanctions.connector import CAPABILITY, ar_repet, un_sc_list, us_ofac_sdn
from legajo.connectors.sanctions.feeds import OfacSdnFeed, RepetFeed, UnConsolidatedFeed
from legajo.workers.connector_worker import execute_all

pytestmark = pytest.mark.integration
TEST_DATABASE = database_url_from_pg_env("legajo_test")


def connect() -> psycopg.Connection[Any]:
    return psycopg.connect(TEST_DATABASE, autocommit=True)


@pytest.fixture
def conn() -> Iterator[psycopg.Connection[Any]]:
    with connect() as connection:
        connection.execute("DELETE FROM mirror_current")
        connection.execute("DELETE FROM mirror_loads")
        yield connection


@pytest.fixture
def feeds(sim: TestClient) -> list[Feed]:
    return [
        UnConsolidatedFeed(sim, "/un/consolidated.xml"),
        OfacSdnFeed(sim, "/ofac/sdn.csv"),
        RepetFeed(sim, "/repet/listado"),
    ]


@pytest.fixture
def lists() -> list[Connector]:
    return [un_sc_list(connect), us_ofac_sdn(connect), ar_repet(connect)]


def screen(
    connectors: list[Connector], scheme: str, name: str
) -> tuple[str, Outcome, list[Fact], str | None]:
    request = Request(CAPABILITY, [(scheme, name)], "t", datetime.now(UTC) + timedelta(seconds=5), "k")
    connector_name, _, result = execute_all(Guard(MemoryState(), sleep=lambda _: None), connectors, request)
    return connector_name, result.outcome, list(result.facts), result.error_detail


def test_each_list_passes_the_contract_suite(
    conn: psycopg.Connection[Any], feeds: list[Feed], lists: list[Connector]
) -> None:
    for feed, connector in zip(feeds, lists, strict=True):
        evidence = MemorySink(feed.version)
        refresh(conn, feed, evidence)
        contract_suite.check_golden_records(connector, evidence)
        assert connector.probe().healthy


def test_list_dates_come_from_the_publishers(conn: psycopg.Connection[Any], feeds: list[Feed]) -> None:
    for feed in feeds:
        refresh(conn, feed, MemorySink(feed.version))
    dates = dict(conn.execute("SELECT source, source_date::text FROM mirror_loads").fetchall())
    assert (dates["un_sc_list"], dates["ar_repet"]) == ("2026-12-10", "2026-12-09")


def test_a_near_match_is_a_hit_with_its_score(
    conn: psycopg.Connection[Any], feeds: list[Feed], lists: list[Connector]
) -> None:
    for feed in feeds:
        refresh(conn, feed, MemorySink(feed.version))
    name, outcome, facts, _ = screen(lists, "person.name", "Héctor Daniel Sosa")
    assert (name, outcome) == ("ar_repet,un_sc_list,us_ofac_sdn", Outcome.OK)
    hits = [f.value for f in facts if f.field == "screening.sanctions_hit"]
    assert [(h["list"], h["entry_id"], h["matched_name"]) for h in hits] == [
        ("us_ofac_sdn", "39001", "SOSA, Hector Danilo")
    ]
    assert 0.85 <= hits[0]["score"] < 1
    counts = {f.country_ext["list"]: f.value for f in facts if f.field == "screening.sanctions_hits"}
    assert counts == {"un_sc_list": 0, "us_ofac_sdn": 1, "ar_repet": 0}


def test_an_alias_and_a_cross_listed_person_hit_every_list_they_are_on(
    conn: psycopg.Connection[Any], feeds: list[Feed], lists: list[Connector]
) -> None:
    for feed in feeds:
        refresh(conn, feed, MemorySink(feed.version))
    _, _, facts, _ = screen(lists, "person.name", "Ramiro Esteban Quintana Velez")
    assert sorted(f.value["list"] for f in facts if f.field == "screening.sanctions_hit") == [
        "ar_repet",
        "un_sc_list",
    ]
    _, _, facts, _ = screen(lists, "entity.name", "F.A.R.")
    assert [f.value["entry_id"] for f in facts if f.field == "screening.sanctions_hit"] == ["6900101"]


def test_unrelated_names_and_wrong_kinds_are_clear(
    conn: psycopg.Connection[Any], feeds: list[Feed], lists: list[Connector]
) -> None:
    for feed in feeds:
        refresh(conn, feed, MemorySink(feed.version))
    for scheme, name in [
        ("person.name", "Juan Carlos Pereyra"),
        ("person.name", "Pedro Sosa"),
        ("person.name", "Naviera Costa Negra"),
    ]:
        _, outcome, facts, _ = screen(lists, scheme, name)
        assert outcome is Outcome.OK
        assert not [f for f in facts if f.field == "screening.sanctions_hit"], name


def test_one_unavailable_list_leaves_screening_unverified(
    conn: psycopg.Connection[Any],
    feeds: list[Feed],
    lists: list[Connector],
    injector: Callable[[str], Inject],
) -> None:
    refresh(conn, feeds[0], MemorySink("un"))
    refresh(conn, feeds[2], MemorySink("repet"))
    injector("ofac")("unavailable", None)
    with pytest.raises(Exception):  # noqa: B017, PT011
        refresh(conn, feeds[1], MemorySink("ofac"))
    _, outcome, facts, detail = screen(lists, "person.name", "Héctor Daniel Sosa")
    assert (outcome, facts, detail) == (Outcome.UNAVAILABLE, [], "list_unavailable: us_ofac_sdn")
    _, outcome, _, _ = screen(lists, "ar.cuit", "30799900013")
    assert outcome is Outcome.INVALID_INPUT
