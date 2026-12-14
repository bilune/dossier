import json
from pathlib import Path

from legajo.llm.provider import Completion, Prompt


class MissingRecording(LookupError):
    pass


class ReplayProvider:
    """Answers from recorded completions keyed by model and request hash (ADR 0014): one JSON file
    per prompt under a directory per model, so evals are reproducible per model."""

    def __init__(self, directory: Path, model: str) -> None:
        self._directory = directory
        self.model = model

    def complete(self, prompt: Prompt) -> Completion:
        request_hash = prompt.request_hash()
        path = self._directory / self.model / f"{request_hash}.json"
        if not path.exists():
            raise MissingRecording(f"no {self.model} recording for {prompt.task} ({request_hash[:12]})")
        return Completion(request_hash, json.loads(path.read_text())["output"], self.model)
