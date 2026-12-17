from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from dossier.common.settings import database_url_from_pg_env
from dossier.connector_sdk import contract_suite
from dossier.connector_sdk.contract import Outcome, Request, Result
from dossier.connector_sdk.contract_suite import Inject
from dossier.connector_sdk.memory_sink import MemorySink
from dossier.connector_sdk.mirror import MIRROR_EMPTY, refresh
from dossier.connector_sdk.resilience import BREAKER_OPEN, BreakerState, Guard, MemoryState
from dossier.connectors.ar_igj.connector import OFFICERS, ROLES, InspeccionGeneralJusticia
from dossier.connectors.ar_igj.feed import IgjFeed
from dossier.connectors.ar_rns.connector import CAPABILITY, RegistroNacionalSociedades
from dossier.connectors.ar_rns.feed import RnsFeed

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


def ask(connector: Any, capability: str, key: tuple[str, str]) -> Result:
    request = Request(capability, [key], "t", datetime.now(UTC) + timedelta(seconds=5), "k")
    return connector.fetch(request, MemorySink("t"))


def test_rns_answers_registration_with_the_dataset_date(
    conn: psycopg.Connection[Any], sim: TestClient
) -> None:
    evidence = MemorySink("rns")
    refresh(conn, RnsFeed(sim, "/datos"), evidence)
    rns = RegistroNacionalSociedades(connect)
    contract_suite.check_golden_records(rns, evidence)
    result = ask(rns, CAPABILITY, ("ar.cuit", "30799900021"))
    facts = {f.field: f for f in result.facts}
    assert facts["entity.legal_address"].value["provincia"] == "CIUDAD AUTONOMA BUENOS AIRES"
    assert facts["entity.fiscal_address"].value["localidad"] == "MERCEDES"
    assert {f.country_ext["source_date"] for f in result.facts} == {"2026-11-20"}
    missing = ask(rns, CAPABILITY, ("ar.cuit", "30799900099"))
    assert (missing.outcome, list(missing.facts)) == (Outcome.NOT_FOUND, [])
    assert missing.snapshots[0].sha256 in evidence.payloads


def test_igj_answers_officers_and_the_reverse_person_search(
    conn: psycopg.Connection[Any], sim: TestClient
) -> None:
    evidence = MemorySink("igj")
    refresh(conn, IgjFeed(sim, "/datos"), evidence)
    igj = InspeccionGeneralJusticia(connect)
    contract_suite.check_golden_records(igj, evidence)
    roles = ask(igj, ROLES, ("ar.dni", "90000001"))
    assert sorted(f.value["company_cuit"] for f in roles.facts) == ["30799900013", "30799900021"]
    assert {f.country_ext["source_date"] for f in roles.facts} == {"2026-12-04"}
    officers = ask(igj, OFFICERS, ("ar.cuit", "30799900064"))
    assert [f.value["name"] for f in officers.facts if f.field == "entity.officer"] == ["SOSA HECTOR DANIEL"]
    assert ask(igj, OFFICERS, ("ar.cuit", "30799900072")).outcome is Outcome.NOT_FOUND
    assert ask(igj, ROLES, ("ar.dni", "90000003")).outcome is Outcome.NOT_FOUND
    assert ask(igj, ROLES, ("ar.cuit", "30799900013")).outcome is Outcome.INVALID_INPUT


@pytest.mark.parametrize("failure", ["unavailable", "malformed", "soap_fault"])
def test_a_failed_refresh_keeps_each_registry(
    conn: psycopg.Connection[Any], sim: TestClient, injector: Callable[[str], Inject], failure: str
) -> None:
    refresh(conn, RnsFeed(sim, "/datos"), MemorySink("rns"))
    refresh(conn, IgjFeed(sim, "/datos"), MemorySink("igj"))
    for service, feed in (("rns", RnsFeed(sim, "/datos")), ("igj", IgjFeed(sim, "/datos"))):
        injector(service)(failure, None)
        with pytest.raises(Exception):  # noqa: B017, PT011
            refresh(conn, feed, MemorySink(service))
        injector(service)(None, None)
    assert (
        ask(RegistroNacionalSociedades(connect), CAPABILITY, ("ar.cuit", "30799900013")).outcome is Outcome.OK
    )
    assert ask(InspeccionGeneralJusticia(connect), ROLES, ("ar.dni", "90000006")).outcome is Outcome.OK
    statuses = conn.execute("SELECT source, status FROM mirror_loads ORDER BY id").fetchall()
    assert statuses == [("ar_rns", "ready"), ("ar_igj", "ready"), ("ar_rns", "failed"), ("ar_igj", "failed")]


@pytest.mark.parametrize("which", ["rns", "igj"])
def test_the_guard_opens_on_an_empty_registry_and_closes_once_it_loads(
    conn: psycopg.Connection[Any], sim: TestClient, which: str
) -> None:
    connector, capability, key, feed = (
        (RegistroNacionalSociedades(connect), CAPABILITY, ("ar.cuit", "30799900013"), RnsFeed(sim, "/datos"))
        if which == "rns"
        else (InspeccionGeneralJusticia(connect), ROLES, ("ar.dni", "90000001"), IgjFeed(sim, "/datos"))
    )
    now = [datetime.now(UTC)]
    guard = Guard(MemoryState(), clock=lambda: now[0], sleep=lambda _: None)
    limits = connector.manifest.limits

    def call() -> Result:
        request = Request(capability, [key], "t", now[0] + timedelta(seconds=5), "k")
        return guard.call(connector, request, MemorySink("t"))

    assert call().error_detail == MIRROR_EMPTY
    for _ in range(limits.breaker_failures):
        call()
    assert call().error_detail == BREAKER_OPEN
    refresh(conn, feed, MemorySink(which))
    now[0] += limits.breaker_open_for + timedelta(seconds=1)
    assert call().outcome is Outcome.OK
    assert guard.state.breaker(connector.manifest.name).state is BreakerState.CLOSED
