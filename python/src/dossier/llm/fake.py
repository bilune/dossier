from collections.abc import Callable, Mapping
from typing import Any

from dossier.llm.provider import Completion, Prompt

Responder = Callable[[Prompt], dict[str, Any]]


class FakeProvider:
    """Answers each task with a deterministic function of the prompt; for tests and local runs."""

    model = "fake"

    def __init__(self, responders: Mapping[str, Responder]) -> None:
        self._responders = responders

    def complete(self, prompt: Prompt) -> Completion:
        responder = self._responders.get(prompt.task)
        if responder is None:
            raise KeyError(f"no fake responder for task {prompt.task!r}")
        return Completion(prompt.request_hash(), responder(prompt), self.model)
