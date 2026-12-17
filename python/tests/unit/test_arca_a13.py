from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from lxml import etree

from dossier.connector_sdk import contract_suite
from dossier.connector_sdk.contract import Outcome, Request
from dossier.connector_sdk.contract_suite import Inject
from dossier.connector_sdk.memory_sink import MemorySink
from dossier.connectors.ar_arca_a13.connector import IDENTITY, TAX_IDS, ArcaPadronA13, _identity, _tax_ids


def ask(
    a13: ArcaPadronA13, capability: str, identifier: tuple[str, str]
) -> tuple[Outcome, dict[str, object]]:
    request = Request(capability, [identifier], "t", datetime.now(UTC) + timedelta(seconds=5), "k")
    sink = MemorySink("test")
    result = a13.fetch(request, sink)
    contract_suite.check_provenance(result.facts, sink)
    return result.outcome, {fact.field: fact.value for fact in result.facts}


def test_a13_passes_the_contract_suite(a13: ArcaPadronA13, injector: Callable[[str], Inject]) -> None:
    contract_suite.check_golden_records(a13)
    contract_suite.check_guard(a13, ("ar.cuil", "20900000015"), injector("a13"))


def test_a_dni_resolves_to_its_cuil(a13: ArcaPadronA13) -> None:
    assert ask(a13, TAX_IDS, ("ar.dni", "90000002")) == (Outcome.OK, {"person.tax_id": "27900000028"})


def test_a_deceased_person_carries_the_date(a13: ArcaPadronA13) -> None:
    outcome, facts = ask(a13, IDENTITY, ("ar.cuil", "20900000031"))
    assert outcome is Outcome.OK
    assert facts["person.deceased"] is True
    assert facts["person.deceased_on"] == "2025-08-30"
    assert facts["person.status"] == "inactive"


@pytest.mark.parametrize(
    ("capability", "identifier", "outcome"),
    [
        (TAX_IDS, ("ar.dni", "90000099"), Outcome.NOT_FOUND),
        (IDENTITY, ("ar.cuil", "20900000996"), Outcome.NOT_FOUND),
        (TAX_IDS, ("ar.dni", "12ab"), Outcome.INVALID_INPUT),
        (IDENTITY, ("ar.dni", "90000001"), Outcome.INVALID_INPUT),
        (IDENTITY, ("ar.cuil", "20900000016"), Outcome.INVALID_INPUT),
        (IDENTITY, ("ar.cuil", "\u00b20900000015"), Outcome.INVALID_INPUT),
        (TAX_IDS, ("ar.dni", "90000001\n"), Outcome.INVALID_INPUT),
    ],
)
def test_a13_outcomes(
    a13: ArcaPadronA13, capability: str, identifier: tuple[str, str], outcome: Outcome
) -> None:
    request = Request(capability, [identifier], "t", datetime.now(UTC) + timedelta(seconds=5), "k")
    sink = MemorySink("test")
    result = a13.fetch(request, sink)
    assert result.outcome is outcome
    assert not result.facts
    if outcome is Outcome.NOT_FOUND:
        assert result.snapshots[0].sha256 in sink.payloads


def test_a13_classifies_injected_failures(a13: ArcaPadronA13, injector: Callable[[str], Inject]) -> None:
    inject = injector("a13")
    inject("malformed", 1)
    assert ask(a13, TAX_IDS, ("ar.dni", "90000001"))[0] is Outcome.PARSE_ERROR
    inject("soap_fault", 1)
    assert ask(a13, TAX_IDS, ("ar.dni", "90000001"))[0] is Outcome.UNAVAILABLE
    assert a13.probe().healthy


def test_a13_takes_exactly_one_identifier(a13: ArcaPadronA13) -> None:
    identifiers = [("ar.dni", "90000001"), ("ar.cuil", "27900000028")]
    request = Request(TAX_IDS, identifiers, "t", datetime.now(UTC) + timedelta(seconds=5), "k")
    assert a13.fetch(request, MemorySink("test")).outcome is Outcome.INVALID_INPUT


PERSONA = (
    '<Body><ns2:getPersonaResponse xmlns:ns2="http://a13.soap.ws.server.puc.sr/"><personaReturn><persona>'
    "<apellido>PEREYRA</apellido><nombre>JUAN CARLOS</nombre><estadoClave>ACTIVO</estadoClave>"
    "<idPersona>20900000015</idPersona>{extra}</persona></personaReturn></ns2:getPersonaResponse></Body>"
)


@pytest.mark.parametrize(
    "extra",
    [
        "<numeroDocumento>90000001</numeroDocumento>",
        "<fechaNacimiento>1975-03-14</fechaNacimiento>",
        "<numeroDocumento>90000001</numeroDocumento><fechaNacimiento>1975-03-14</fechaNacimiento>"
        "<fechaFallecimiento>30/08/2025</fechaFallecimiento>",
        "<numeroDocumento>90000001</numeroDocumento><fechaNacimiento>1966-02-31T00:00:00-03:00</fechaNacimiento>",
    ],
)
def test_incomplete_or_malformed_identities_are_parse_errors(extra: str) -> None:
    root = etree.fromstring(PERSONA.format(extra=extra))
    assert _identity(root, ("ar.cuil", "20900000015"), "sha") is None


def test_an_empty_death_date_is_alive() -> None:
    extra = (
        "<numeroDocumento>90000001</numeroDocumento><fechaNacimiento>1975-03-14</fechaNacimiento>"
        "<fechaFallecimiento/>"
    )
    facts = _identity(etree.fromstring(PERSONA.format(extra=extra)), ("ar.cuil", "20900000015"), "sha")
    assert facts is not None
    assert {f.field: f.value for f in facts}["person.deceased"] is False


def test_a_persona_answer_is_not_a_tax_id_list() -> None:
    extra = "<numeroDocumento>90000001</numeroDocumento><fechaNacimiento>1975-03-14</fechaNacimiento>"
    assert _tax_ids(etree.fromstring(PERSONA.format(extra=extra)), ("ar.dni", "90000002"), "sha") is None


@pytest.mark.parametrize(("key", "key_type"), [("20900000082", "CUIL"), ("23900000081", "CUIT")])
def test_the_simulator_keeps_each_key_type(
    a13: ArcaPadronA13, sim: TestClient, key: str, key_type: str
) -> None:
    request = Request(IDENTITY, [("ar.cuil", key)], "t", datetime.now(UTC) + timedelta(seconds=5), "k")
    sink = MemorySink("test")
    result = a13.fetch(request, sink)
    assert result.outcome is Outcome.OK
    root = etree.fromstring(sink.payloads[result.snapshots[0].sha256])
    assert root.findtext(".//tipoClave") == key_type
    assert {f.field: f.value for f in result.facts}["person.birth_date"] == "1966-02-11"
