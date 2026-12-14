"""Spans leave the process only through this exporter (ADR 0009). Request URLs, exception messages
and status descriptions can carry names or identifiers that no pattern recognises, so they are
dropped; every other string is masked with the log redaction patterns."""

from collections.abc import Mapping, Sequence
from typing import Any

from opentelemetry.sdk.trace import Event, ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
from opentelemetry.trace import Status

from legajo.common.redaction import MASK, redact

DROPPED = frozenset({"url.query", "exception.message", "http.target", "url.full", "http.url"})


class RedactingSpanExporter(SpanExporter):
    def __init__(self, exporter: SpanExporter) -> None:
        self._exporter = exporter

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        return self._exporter.export([redacted(span) for span in spans])

    def shutdown(self) -> None:
        self._exporter.shutdown()

    def force_flush(self, timeout_millis: int = 30_000) -> bool:
        return self._exporter.force_flush(timeout_millis)


def redacted(span: ReadableSpan) -> ReadableSpan:
    return ReadableSpan(
        name=redact(span.name),
        context=span.context,
        parent=span.parent,
        resource=span.resource,
        attributes=attributes(span.attributes or {}),
        events=[Event(e.name, attributes(e.attributes or {}), e.timestamp) for e in span.events],
        links=span.links,
        kind=span.kind,
        status=Status(span.status.status_code),
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope,
    )


def attributes(values: Mapping[str, Any]) -> dict[str, Any]:
    result = {key: value(key, item) for key, item in values.items() if key not in DROPPED}
    # A path that matched no route is the caller's raw input.
    if "url.path" in result:
        result["url.path"] = values.get("http.route") or MASK
    return result


def value(key: str, item: object) -> object:
    if key == "exception.stacktrace" and isinstance(item, str):
        return frames(item)
    if isinstance(item, str):
        return redact(item)
    if isinstance(item, Sequence):
        items: Sequence[object] = item  # pyright: ignore[reportUnknownVariableType]
        return tuple(redact(i) if isinstance(i, str) else i for i in items)
    return item


def frames(stacktrace: str) -> str:
    """Python ends each traceback, a cause's included, with "Type: message"; keep the indented frame
    lines only."""
    return "\n".join(line for line in stacktrace.splitlines() if line.startswith("  "))
