from pathlib import Path

from legajo.connector_sdk.contract import Connector
from legajo.connectors.ar_arca_a13.connector import ArcaPadronA13
from legajo.connectors.ar_arca_ci.connector import ArcaConstancia
from legajo.connectors.system_echo import SystemEcho
from legajo.contracts.capability_catalog import CapabilityCatalog

CATALOG = CapabilityCatalog.model_validate_json(
    (Path(__file__).parents[3] / "contracts" / "capabilities.json").read_text()
).capabilities


def test_every_connector_capability_is_in_the_catalog_with_schemes_it_accepts(
    arca: ArcaConstancia, a13: ArcaPadronA13
) -> None:
    connectors: list[Connector] = [SystemEcho(), arca, a13]
    for connector in connectors:
        for capability in connector.manifest.capabilities:
            assert capability in CATALOG, capability
            entry = CATALOG[capability]
            accepted = connector.manifest.input_schemes
            assert set(entry.subject_schemes) & accepted, (connector.manifest.name, capability)
            assert set(entry.extra_schemes) <= accepted, (connector.manifest.name, capability)


def test_golden_records_ask_and_answer_within_the_catalog(arca: ArcaConstancia, a13: ArcaPadronA13) -> None:
    connectors: list[Connector] = [SystemEcho(), arca, a13]
    for connector in connectors:
        for request, facts in connector.golden_records():
            entry = CATALOG[request.capability]
            assert request.identifiers[0][0] in entry.subject_schemes
            assert {fact.field for fact in facts} <= set(entry.fields)
