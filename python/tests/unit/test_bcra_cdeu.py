from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

import pytest

from legajo.connector_sdk import contract_suite
from legajo.connector_sdk.contract import Fact, Outcome, Request, Result
from legajo.connector_sdk.contract_suite import Inject
from legajo.connector_sdk.memory_sink import MemorySink
from legajo.connectors.ar_bcra_cdeu.connector import DEBTS, REJECTED_CHECKS, STATUS, BcraCentralDeudores


def ask(bcra: BcraCentralDeudores, capability: str, key: tuple[str, str]) -> tuple[Result, MemorySink]:
    sink = MemorySink("test")
    result = bcra.fetch(Request(capability, [key], "t", datetime.now(UTC) + timedelta(seconds=5), "k"), sink)
    contract_suite.check_provenance(result.facts, sink)
    return result, sink


def by_field(facts: Sequence[Fact]) -> dict[str, list[Fact]]:
    grouped: dict[str, list[Fact]] = {}
    for fact in facts:
        grouped.setdefault(fact.field, []).append(fact)
    return grouped


def test_bcra_passes_the_contract_suite(bcra: BcraCentralDeudores, injector: Callable[[str], Inject]) -> None:
    contract_suite.check_golden_records(bcra)
    contract_suite.check_guard(bcra, ("ar.cuit", "30799900013"), injector("bcra"))
    assert bcra.probe().healthy


def test_every_situation_has_a_canonical_status() -> None:
    assert sorted(STATUS) == [1, 2, 3, 4, 5, 6]
    assert len(set(STATUS.values())) == 6


def test_an_irrecoverable_debtor_in_court(bcra: BcraCentralDeudores) -> None:
    result, _ = ask(bcra, DEBTS, ("ar.cuit", "30799900064"))
    facts = by_field(result.facts)
    assert facts["credit.status"][0].value == "irrecoverable"
    assert facts["credit.status"][0].country_ext["ar.situacion"] == 5
    assert facts["credit.lender"][0].value["judicial_process"] is True
    assert facts["credit.total_debt_ars"][0].value == 15_400_000


def test_rejected_checks_keep_cause_and_payment(bcra: BcraCentralDeudores) -> None:
    result, _ = ask(bcra, REJECTED_CHECKS, ("ar.cuil", "20900000058"))
    facts = by_field(result.facts)
    assert (
        facts["credit.rejected_checks_count"][0].value,
        facts["credit.rejected_checks_unpaid"][0].value,
    ) == (1, 0)
    assert facts["credit.rejected_check"][0].value["cause"] == "SIN FONDOS"
    assert facts["credit.rejected_check"][0].value["paid_on"] == "2025-04-02"
    none, _ = ask(bcra, REJECTED_CHECKS, ("ar.cuit", "30799900013"))
    assert {f.field: f.value for f in none.facts} == {
        "credit.rejected_checks_count": 0,
        "credit.rejected_checks_unpaid": 0,
    }


def test_none_reported_keeps_the_404_as_evidence(bcra: BcraCentralDeudores) -> None:
    result, sink = ask(bcra, DEBTS, ("ar.cuit", "30799900048"))
    assert result.outcome is Outcome.OK
    assert b"No se encontr" in sink.payloads[result.snapshots[0].sha256]


@pytest.mark.parametrize(
    ("failure", "outcome"),
    [
        ("rate_limited", Outcome.RATE_LIMITED),
        ("unavailable", Outcome.UNAVAILABLE),
        ("soap_fault", Outcome.UNAVAILABLE),
        ("malformed", Outcome.PARSE_ERROR),
    ],
)
def test_bcra_classifies_injected_failures(
    bcra: BcraCentralDeudores, injector: Callable[[str], Inject], failure: str, outcome: Outcome
) -> None:
    injector("bcra")(failure, 1)
    assert ask(bcra, DEBTS, ("ar.cuit", "30799900013"))[0].outcome is outcome


def test_invalid_identifiers_never_call(bcra: BcraCentralDeudores) -> None:
    for key in [("ar.cuit", "30799900014"), ("ar.dni", "90000001"), ("ar.cuit", "³0799900013")]:
        contract_suite.check_outcome(bcra, key, Outcome.INVALID_INPUT)
