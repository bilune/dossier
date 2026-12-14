import json
from pathlib import Path

from legajo.llm.provider import Completion, Prompt


class MissingRecording(LookupError):
    pass


class ReplayProvider:
    """Answers from recorded completions, one JSON file per request hash, so evals are reproducible."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def complete(self, prompt: Prompt) -> Completion:
        request_hash = prompt.request_hash()
        path = self._directory / f"{request_hash}.json"
        if not path.exists():
            raise MissingRecording(
                f"no recording for {prompt.task} ({request_hash[:12]}) in {self._directory}"
            )
        recorded = json.loads(path.read_text())
        return Completion(request_hash, recorded["output"], recorded["model"])
