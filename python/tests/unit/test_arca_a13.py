from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from legajo.connector_sdk import contract_suite
from legajo.connector_sdk.contract import Outcome, Request
from legajo.connector_sdk.contract_suite import Inject
from legajo.connector_sdk.memory_sink import MemorySink
from legajo.connectors.ar_arca_a13.connector import IDENTITY, TAX_IDS, ArcaPadronA13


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
