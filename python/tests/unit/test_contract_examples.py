from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from dossier.contracts.capability_catalog import CapabilityCatalog
from dossier.contracts.connector_result import ConnectorResult
from dossier.contracts.connector_task import ConnectorTask
from dossier.contracts.document_extraction import DocumentExtraction
from dossier.contracts.document_pages import DocumentPages
from dossier.contracts.document_validation import DocumentValidation

CONTRACTS = Path(__file__).parents[3] / "contracts"
MODELS: dict[str, type[BaseModel]] = {
    "capability_catalog": CapabilityCatalog,
    "connector_result": ConnectorResult,
    "connector_task": ConnectorTask,
    "document_extraction": DocumentExtraction,
    "document_pages": DocumentPages,
    "document_validation": DocumentValidation,
}
CASES = sorted((CONTRACTS / "examples").glob("*/*/*.json"))


@pytest.mark.parametrize("path", CASES, ids=lambda p: "/".join(p.parts[-3:]))
def test_generated_models_agree_with_the_shared_examples(path: Path) -> None:
    model = MODELS[path.parts[-3]]
    if path.parts[-2] == "valid":
        model.model_validate_json(path.read_text())
    else:
        with pytest.raises(ValidationError):
            model.model_validate_json(path.read_text())


def test_every_schema_has_a_model_and_valid_and_invalid_examples() -> None:
    schemas = {p.stem for p in (CONTRACTS / "schemas").glob("*.json")}
    assert set(MODELS) == schemas
    for schema in schemas:
        for kind in ("valid", "invalid"):
            assert list((CONTRACTS / "examples" / schema / kind).glob("*.json")), f"{schema}/{kind}"
