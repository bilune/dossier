import json
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from dossier.connector_sdk import contract_suite
from dossier.connector_sdk.contract import Fact, Outcome, Request, Result
from dossier.connector_sdk.contract_suite import Inject
from dossier.connector_sdk.memory_sink import MemorySink
from dossier.connector_sdk.resilience import Guard, MemoryState
from dossier.connectors.ar_bcra_cdeu.connector import DEBTS, REJECTED_CHECKS, STATUS, BcraCentralDeudores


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


def test_every_situation_has_its_canonical_status() -> None:
    assert STATUS == {
        1: "normal",
        2: "special_watch",
        3: "substandard",
        4: "high_insolvency_risk",
        5: "irrecoverable",
        6: "irrecoverable_technical",
    }


def test_an_irrecoverable_debtor_in_court(bcra: BcraCentralDeudores) -> None:
    result, _ = ask(bcra, DEBTS, ("ar.cuit", "30799900064"))
    facts = by_field(result.facts)
    assert facts["credit.status"][0].value == "irrecoverable"
    assert facts["credit.status"][0].country_ext["ar.situacion"] == 5
    assert facts["credit.lender"][0].value["judicial_process"] is True
    assert facts["credit.total_debt_ars"][0].value == 15_400_000


def test_rejected_checks_keep_cause_and_payment(bcra: BcraCentralDeudores) -> None:
    result, person_sink = ask(bcra, REJECTED_CHECKS, ("ar.cuil", "20900000058"))
    facts = by_field(result.facts)
    assert (
        facts["credit.rejected_checks_count"][0].value,
        facts["credit.rejected_checks_unpaid"][0].value,
    ) == (1, 0)
    assert facts["credit.rejected_check"][0].value["cause"] == "SIN FONDOS"
    assert facts["credit.rejected_check"][0].value["paid_on"] == "2025-04-02"
    assert facts["credit.rejected_check"][0].value["amount_ars"] == 115000.0
    litoral, sink = ask(bcra, REJECTED_CHECKS, ("ar.cuit", "30799900064"))
    assert by_field(litoral.facts)["credit.rejected_check"][0].value["amount_ars"] == 1820000.5
    for answer, personal in (
        (sink.payloads[litoral.snapshots[0].sha256], False),
        (person_sink.payloads[result.snapshots[0].sha256], True),
    ):
        detail = json.loads(answer)["results"]["causales"][0]["entidades"][0]["detalle"][0]
        assert detail["ctaPersonal"] is personal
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


def test_the_real_limits_retry_one_transient_failure(
    bcra: BcraCentralDeudores, injector: Callable[[str], Inject]
) -> None:
    injector("bcra")("unavailable", 1)
    guard = Guard(MemoryState(), sleep=lambda _: None)
    request = Request(DEBTS, [("ar.cuit", "30799900013")], "t", datetime.now(UTC) + timedelta(seconds=5), "k")
    assert guard.call(bcra, request, MemorySink("t")).outcome is Outcome.OK


class Canned:
    def __init__(self, status: int, body: bytes) -> None:
        self.status, self.body = status, body

    def get(self, url: str, timeout: float | None = None) -> httpx.Response:
        return httpx.Response(self.status, content=self.body, request=httpx.Request("GET", url))


NO_DATA_BODY = (
    '{"status":404,"errorMessages":["No se encontr\u00f3 datos para la identificaci\u00f3n ingresada."]}'
)


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (
            200,
            b'{"status":200,"results":{"identificacion":30799900013,"denominacion":"X","periodos":[{"periodo":"202610","entidades":[{"entidad":"B","situacion":1,"monto":null,"diasAtrasoPago":0,"procesoJud":false}]}]}}',
        ),
        (200, b'{"status":200,"results":{"identificacion":30799900013,"denominacion":"X","periodos":null}}'),
        (404, b"[]"),
        (404, b'{"status":404,"errorMessages":["Route not found"]}'),
        (404, '{"status":404,"errorMessages":["No se encontr\u00f3 la ruta solicitada."]}'.encode()),
    ],
    ids=["null-amount", "null-periods", "list-404", "other-404", "spanish-route-404"],
)
def test_malformed_answers_are_parse_errors_with_their_snapshot(status: int, body: bytes) -> None:
    connector = BcraCentralDeudores(Canned(status, body), "", "30799900013")  # type: ignore[arg-type]
    sink = MemorySink("t")
    request = Request(DEBTS, [("ar.cuit", "30799900013")], "t", datetime.now(UTC) + timedelta(seconds=5), "k")
    result = connector.fetch(request, sink)
    assert result.outcome is Outcome.PARSE_ERROR
    assert result.snapshots[0].sha256 in sink.payloads


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (200, b"\x00garbage"),
        (404, b'{"status":404,"errorMessages":["Route not found"]}'),
        (200, b'{"status":200,"results":{"identificacion":30799900013,"denominacion":"X","periodos":null}}'),
    ],
)
def test_the_probe_rejects_unrecognizable_answers(status: int, body: bytes) -> None:
    connector = BcraCentralDeudores(Canned(status, body), "", "30799900013")  # type: ignore[arg-type]
    assert not connector.probe().healthy


def test_the_probe_accepts_the_no_data_answer() -> None:
    connector = BcraCentralDeudores(Canned(404, NO_DATA_BODY.encode()), "", "30799900013")  # type: ignore[arg-type]
    assert connector.probe().healthy


def test_a_non_finite_check_amount_is_a_parse_error() -> None:
    body = (
        b'{"status":200,"results":{"identificacion":30799900013,"denominacion":"X",'
        b'"causales":[{"causal":"SIN FONDOS","entidades":[{"entidad":1,"detalle":'
        b'[{"nroCheque":1,"fechaRechazo":"2026-01-01","monto":"NaN","fechaPago":null}]}]}]}}'
    )
    connector = BcraCentralDeudores(Canned(200, body), "", "30799900013")  # type: ignore[arg-type]
    request = Request(
        REJECTED_CHECKS, [("ar.cuit", "30799900013")], "t", datetime.now(UTC) + timedelta(seconds=5), "k"
    )
    assert connector.fetch(request, MemorySink("t")).outcome is Outcome.PARSE_ERROR


def test_one_tenant_cannot_drain_the_connector_budget(bcra: BcraCentralDeudores) -> None:
    start = datetime.now(UTC)
    clock = [start]
    waited: list[str] = []

    def sleep(seconds: float) -> None:
        waited.append(tenant)
        clock[0] += timedelta(seconds=seconds)

    guard = Guard(MemoryState(), clock=lambda: clock[0], sleep=sleep, rng=lambda: 0.5)
    tenant = "a"

    def call() -> Outcome:
        request = Request(DEBTS, [("ar.cuit", "30799900013")], tenant, clock[0] + timedelta(seconds=5), "k")
        return guard.call(bcra, request, MemorySink("t")).outcome

    assert [call() for _ in range(3)] == [Outcome.OK] * 3
    assert waited == []
    assert call() is Outcome.OK
    assert waited
    assert set(waited) == {"a"}
    tenant, waits_so_far = "b", len(waited)
    assert call() is Outcome.OK
    assert len(waited) == waits_so_far
