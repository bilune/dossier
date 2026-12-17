"""A provider wrapper that records each completion as a span of the caller's trace. Attributes name
the task and model only: prompts and outputs carry document text and never go on a span."""

from opentelemetry import trace

from dossier.llm.provider import Completion, Prompt, Provider

tracer = trace.get_tracer("dossier.llm")


class TracedProvider:
    def __init__(self, provider: Provider) -> None:
        self._provider = provider

    def complete(self, prompt: Prompt) -> Completion:
        with tracer.start_as_current_span("llm.complete") as span:
            span.set_attribute("dossier.llm.task", prompt.task)
            span.set_attribute("dossier.llm.prompt_version", prompt.prompt_version)
            completion = self._provider.complete(prompt)
            span.set_attribute("dossier.llm.model", completion.model)
            return completion
