"""The LLM gateway's provider interface. Only fake and replay providers exist (ADR 0014); live
providers implement the same protocol later."""

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class Completion:
    request_hash: str
    output: dict[str, Any]
    model: str


@dataclass(frozen=True)
class Prompt:
    task: str
    prompt_version: str
    input: dict[str, Any]
    output_schema: dict[str, Any]

    def request_hash(self) -> str:
        canonical = json.dumps(
            {
                "task": self.task,
                "version": self.prompt_version,
                "input": self.input,
                "schema": self.output_schema,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode()).hexdigest()


class Provider(Protocol):
    def complete(self, prompt: Prompt) -> Completion: ...
