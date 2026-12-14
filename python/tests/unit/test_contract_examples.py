import json
from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from legajo.contracts.connector_result import ConnectorResult
from legajo.contracts.connector_task import ConnectorTask

EXAMPLES = Path(__file__).parents[3] / "contracts" / "examples"
MODELS: dict[str, type[BaseModel]] = {"connector_result": ConnectorResult, "connector_task": ConnectorTask}
CASES = sorted(EXAMPLES.glob("*/*/*.json"))


@pytest.mark.parametrize("path", CASES, ids=lambda p: "/".join(p.parts[-3:]))
def test_generated_models_agree_with_the_shared_examples(path: Path) -> None:
    model = MODELS[path.parts[-3]]
    payload = json.loads(path.read_text())
    if path.parts[-2] == "valid":
        model.model_validate(payload)
    else:
        with pytest.raises(ValidationError):
            model.model_validate(payload)


def test_every_schema_has_examples() -> None:
    assert {p.parts[-3] for p in CASES} == set(MODELS)
