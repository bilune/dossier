import json
import re
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader

from dossier.common.settings import database_url_from_pg_env, settings
from dossier.connector_sdk import contract_suite
from dossier.connector_sdk.contract import Connector, Fact, Outcome, Request, Result
from dossier.connector_sdk.contract_suite import Inject
from dossier.connector_sdk.memory_sink import MemorySink
from dossier.connector_sdk.mirror import MIRROR_EMPTY, Download, Feed, refresh
from dossier.connector_sdk.resilience import BREAKER_OPEN, BreakerState, Guard, MemoryState
from dossier.connectors.ar_arca.credentials import generate_development
from dossier.connectors.sanctions.connector import CAPABILITY, ar_repet, un_sc_list, us_ofac_sdn
from dossier.connectors.sanctions.feeds import MalformedListError, OfacSdnFeed, RepetFeed, UnConsolidatedFeed
from dossier.workers import connector_worker
from dossier.workers.__main__ import build_registry
from dossier.workers.connector_worker import execute_all, run_once

pytestmark = pytest.mark.integration
TEST_DATABASE = database_url_from_pg_env("dossier_test")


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
    _, _, facts, _ = screen(lists, "person.name", "Raimiro\u2011Quientana")
    listed = {f.value["list"]: f.value["listed_name"] for f in facts if f.field == "screening.sanctions_hit"}
    assert listed["un_sc_list"] == "RAMIRO ESTEBAN QUINTANA VELEZ"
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


def test_an_incomplete_un_list_is_refused(conn: psycopg.Connection[Any], sim: TestClient) -> None:
    first = refresh(conn, UnConsolidatedFeed(sim, "/un/consolidated.xml"), MemorySink("un"))

    for replacement in (b"", b"<ENTITIES/>"):

        class WithoutEntities(UnConsolidatedFeed):
            def download(self, replacement: bytes = replacement) -> Download:
                real = super().download()
                payload = re.sub(rb"<ENTITIES>.*</ENTITIES>", replacement, real.payload)
                return Download(payload, real.operation, real.content_type, real.source_date)

        with pytest.raises(MalformedListError):
            refresh(conn, WithoutEntities(sim, "/un/consolidated.xml"), MemorySink("un"))
    assert conn.execute("SELECT load_id FROM mirror_current").fetchone() == (first,)


@pytest.mark.parametrize("index", [0, 1, 2])
def test_the_guard_opens_on_an_empty_list_and_closes_once_it_loads(
    conn: psycopg.Connection[Any], feeds: list[Feed], lists: list[Connector], index: int
) -> None:
    connector, feed = lists[index], feeds[index]
    now = [datetime.now(UTC)]
    guard = Guard(MemoryState(), clock=lambda: now[0], sleep=lambda _: None)
    limits = connector.manifest.limits

    def call() -> Result:
        request = Request(
            CAPABILITY, [("person.name", "Bruno Villegas")], "t", now[0] + timedelta(seconds=5), "k"
        )
        return guard.call(connector, request, MemorySink("t"))

    assert call().error_detail == MIRROR_EMPTY
    for _ in range(limits.breaker_failures):
        call()
    assert call().error_detail == BREAKER_OPEN
    refresh(conn, feed, MemorySink("list"))
    now[0] += limits.breaker_open_for + timedelta(seconds=1)
    assert call().outcome is Outcome.OK
    assert guard.state.breaker(connector.manifest.name).state is BreakerState.CLOSED


def metric_points(reader: InMemoryMetricReader, name: str) -> dict[tuple[Any, Any], Any]:
    """A counter's value or a histogram's count per connector and outcome."""
    data = reader.get_metrics_data()
    assert data
    return {
        (p.attributes["connector"], p.attributes["outcome"]): getattr(p, "value", None)
        or getattr(p, "count", None)
        for r in data.resource_metrics
        for sc in r.scope_metrics
        for m in sc.metrics
        if m.name == name
        for p in m.data.data_points
        if p.attributes
    }


def test_the_worker_routes_screening_to_every_registered_list(
    conn: psycopg.Connection[Any], feeds: list[Feed], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    generate_development(tmp_path)
    monkeypatch.setattr(settings(), "arca_credentials_dir", tmp_path)
    monkeypatch.setattr(settings(), "database_url", TEST_DATABASE)
    for feed in feeds:
        refresh(conn, feed, MemorySink(feed.version))
    conn.execute("DELETE FROM connector_tasks")
    conn.execute("DELETE FROM tenants WHERE name = 'sanctions-test'")
    tenant = conn.execute(
        "INSERT INTO tenants (name, created_at, updated_at) "
        "VALUES ('sanctions-test', now(), now()) RETURNING id"
    ).fetchone()
    assert tenant
    conn.execute(
        """
        INSERT INTO connector_tasks (id, tenant_id, capability, country, identifiers, idempotency_key,
                                     deadline_at, trace_context, created_at, updated_at)
        VALUES (%s, %s, 'screening.sanctions', 'ar', %s, %s, now() + interval '1 minute', '{}', now(), now())
        """,
        (uuid.uuid4(), tenant[0], json.dumps([["person.name", "Hector Daniel Sosa"]]), str(uuid.uuid4())),
    )
    reader = InMemoryMetricReader()
    meter = MeterProvider(metric_readers=[reader]).get_meter("test")
    with (
        httpx.Client() as http,
        patch.object(connector_worker, "task_count", meter.create_counter("dossier.connector.tasks")),
        patch.object(connector_worker, "task_duration", meter.create_histogram("dossier.connector.duration")),
    ):
        assert run_once(conn, build_registry(http), Guard(MemoryState(), sleep=lambda _: None))
    lists = ["ar_repet", "un_sc_list", "us_ofac_sdn"]
    assert metric_points(reader, "dossier.connector.tasks") == {(name, "ok"): 1 for name in lists}
    assert metric_points(reader, "dossier.connector.duration") == {(name, "ok"): 1 for name in lists}
    row = conn.execute("SELECT outcome, connector, result FROM connector_tasks").fetchone()
    assert row is not None
    outcome, connector, result = row
    assert (outcome, connector, result["scope"]) == ("ok", "ar_repet,un_sc_list,us_ofac_sdn", "tenant")
    assert len(result["snapshots"]) == 3
    assert [f["value"]["entry_id"] for f in result["facts"] if f["field"] == "screening.sanctions_hit"] == [
        "39001"
    ]
    conn.execute("DELETE FROM connector_tasks")
    conn.execute("DELETE FROM tenants WHERE name = 'sanctions-test'")
