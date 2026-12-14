import json
from pathlib import Path
from typing import Any

import pytest

from legajo.llm.fake import FakeProvider
from legajo.llm.provider import Prompt
from legajo.llm.replay import MissingRecording, ReplayProvider

PROMPT = Prompt("classify", "v1", {"text": "Constancia de inscripción"}, {"type": "object"})


def classify(prompt: Prompt) -> dict[str, Any]:
    return {"document_type": "constancia" if "Constancia" in prompt.input["text"] else "other"}


def test_fake_provider_is_deterministic() -> None:
    provider = FakeProvider({"classify": classify})
    assert provider.complete(PROMPT) == provider.complete(PROMPT)
    assert provider.complete(PROMPT).output == {"document_type": "constancia"}


def test_request_hash_ignores_key_order() -> None:
    reordered = Prompt("classify", "v1", dict(reversed(PROMPT.input.items())), {"type": "object"})
    assert reordered.request_hash() == PROMPT.request_hash()


def test_replay_answers_from_recordings(tmp_path: Path) -> None:
    (tmp_path / f"{PROMPT.request_hash()}.json").write_text(
        json.dumps({"model": "recorded", "output": {"a": 1}})
    )
    assert ReplayProvider(tmp_path).complete(PROMPT).output == {"a": 1}


def test_replay_refuses_unrecorded_prompts(tmp_path: Path) -> None:
    with pytest.raises(MissingRecording):
        ReplayProvider(tmp_path).complete(PROMPT)
