import json
from pathlib import Path
from typing import Any

import pytest

from dossier.llm.fake import FakeProvider
from dossier.llm.provider import Prompt
from dossier.llm.replay import MissingRecording, ReplayProvider

PROMPT = Prompt(
    "classify",
    "v1",
    {"text": "Constancia de inscripción", "meta": {"pages": 1, "source": "upload"}},
    {"type": "object", "required": ["document_type"]},
)


def classify(prompt: Prompt) -> dict[str, Any]:
    return {"document_type": "constancia" if "Constancia" in prompt.input["text"] else "other"}


def test_fake_provider_is_deterministic() -> None:
    provider = FakeProvider({"classify": classify})
    assert provider.complete(PROMPT) == provider.complete(PROMPT)
    assert provider.complete(PROMPT).output == {"document_type": "constancia"}


def test_request_hash_ignores_key_order() -> None:
    reordered = Prompt(
        "classify",
        "v1",
        {"meta": {"source": "upload", "pages": 1}, "text": "Constancia de inscripción"},
        {"required": ["document_type"], "type": "object"},
    )
    assert list(reordered.input) != list(PROMPT.input)
    assert reordered.request_hash() == PROMPT.request_hash()


def test_replay_answers_per_model(tmp_path: Path) -> None:
    for model, answer in (("model-a", 1), ("model-b", 2)):
        (tmp_path / model).mkdir()
        (tmp_path / model / f"{PROMPT.request_hash()}.json").write_text(json.dumps({"output": {"a": answer}}))
    assert ReplayProvider(tmp_path, "model-a").complete(PROMPT).output == {"a": 1}
    assert ReplayProvider(tmp_path, "model-b").complete(PROMPT).output == {"a": 2}


def test_replay_refuses_unrecorded_prompts(tmp_path: Path) -> None:
    with pytest.raises(MissingRecording):
        ReplayProvider(tmp_path, "model-a").complete(PROMPT)
