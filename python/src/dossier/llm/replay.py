import json
from pathlib import Path

from dossier.llm.provider import Completion, Prompt, Provider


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


class RecordingProvider:
    """Answers through another provider and writes each completion where `ReplayProvider` looks it
    up, so a run can be replayed later without the provider."""

    def __init__(self, provider: Provider, directory: Path) -> None:
        self._provider = provider
        self._directory = directory

    def complete(self, prompt: Prompt) -> Completion:
        completion = self._provider.complete(prompt)
        path = self._directory / completion.model / f"{completion.request_hash}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {"task": prompt.task, "prompt_version": prompt.prompt_version, "output": completion.output}
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        return completion
