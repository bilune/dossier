from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from dossier.common.catalog import CatalogError, require_catalogued
from dossier.common.settings import settings
from dossier.connector_sdk.contract import Connector
from dossier.connectors.ar_arca.credentials import generate_development
from dossier.contracts.capability_catalog import CapabilityCatalog
from dossier.workers.__main__ import build_registry

CATALOG = CapabilityCatalog.model_validate_json(
    (Path(__file__).parents[3] / "contracts" / "capabilities.json").read_text()
).capabilities


@pytest.fixture
def registered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Connector]]:
    """The worker's own registry, so a connector registered there cannot skip the catalog."""
    generate_development(tmp_path)
    monkeypatch.setattr(settings(), "arca_credentials_dir", tmp_path)
    with httpx.Client() as http:
        yield build_registry(http).all()


def test_every_registered_capability_is_in_the_catalog_with_schemes_it_accepts(
    registered: list[Connector],
) -> None:
    for connector in registered:
        for capability in connector.manifest.capabilities:
            assert capability in CATALOG, capability
            entry = CATALOG[capability]
            accepted = connector.manifest.input_schemes
            assert set(entry.subject_schemes) <= accepted, (connector.manifest.name, capability)
            assert set(entry.extra_schemes) <= accepted, (connector.manifest.name, capability)


def test_golden_records_ask_and_answer_within_the_catalog(registered: list[Connector]) -> None:
    for connector in registered:
        for request, facts in connector.golden_records():
            entry = CATALOG[request.capability]
            assert request.identifiers[0][0] in entry.subject_schemes
            assert {fact.field for fact in facts} <= set(entry.fields)


def test_the_worker_refuses_capabilities_missing_from_the_catalog() -> None:
    with pytest.raises(CatalogError, match=r"made\.up"):
        require_catalogued({"system.echo", "made.up"})
