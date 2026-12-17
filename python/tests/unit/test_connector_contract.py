from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from dossier.connector_sdk import contract_suite
from dossier.connector_sdk.contract import Connector, Outcome
from dossier.connectors.ar_arca_ci.connector import ArcaConstancia
from dossier.connectors.system_echo import SystemEcho


def test_system_echo_passes_the_contract_suite() -> None:
    contract_suite.check_golden_records(SystemEcho())
    contract_suite.check_outcome(SystemEcho(), ("ar.cuit", "30799900013"), Outcome.INVALID_INPUT)


def test_arca_passes_the_contract_suite(arca: ArcaConstancia) -> None:
    contract_suite.check_golden_records(arca)


@pytest.mark.parametrize(
    ("cuit", "outcome"),
    [
        ("30799900021", Outcome.OK),
        ("30799900056", Outcome.NOT_FOUND),
        ("30799900014", Outcome.INVALID_INPUT),
    ],
)
def test_arca_outcomes(arca: ArcaConstancia, cuit: str, outcome: Outcome) -> None:
    contract_suite.check_outcome(arca, ("ar.cuit", cuit), outcome)


@pytest.mark.parametrize(
    ("failure", "outcome"),
    [
        ("unavailable", Outcome.UNAVAILABLE),
        ("soap_fault", Outcome.UNAVAILABLE),
        ("malformed", Outcome.PARSE_ERROR),
    ],
)
def test_arca_classifies_injected_failures(
    arca: ArcaConstancia, sim: TestClient, failure: str, outcome: Outcome
) -> None:
    arca.probe()
    contract_suite.check_outcome(arca, ("ar.cuit", "30799900013"), Outcome.OK)
    injection = {"service": "constancia", "failure": failure, "count": 1}
    sim.post("/_control/inject", json=injection)  # pyright: ignore[reportUnknownMemberType]
    contract_suite.check_outcome(arca, ("ar.cuit", "30799900013"), outcome)
    contract_suite.check_outcome(arca, ("ar.cuit", "30799900013"), Outcome.OK)


def test_arca_passes_the_guard_checks(
    arca: ArcaConstancia, injector: Callable[[str], contract_suite.Inject]
) -> None:
    contract_suite.check_guard(arca, ("ar.cuit", "30799900013"), injector("constancia"))


def test_arca_probe_reads_the_dummy_operation(arca: ArcaConstancia) -> None:
    health = arca.probe()
    assert health.healthy
    assert health.detail == "OK/OK/OK"


def test_connectors_satisfy_the_protocol(arca: ArcaConstancia) -> None:
    connectors: list[Connector] = [SystemEcho(), arca]
    assert {c.manifest.name for c in connectors} == {"system_echo", "ar_arca_ci"}
