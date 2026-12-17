"""One trace per submission reaches the document pipeline, and nothing identifying goes on a span or
a metric (c4.md §7.1, ADR 0009)."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any, NoReturn
from unittest.mock import patch

import httpx
import pytest
from fastapi.telemetry import TelemetryConfig
from fastapi.testclient import TestClient
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from dossier.common.span_redaction import RedactingSpanExporter
from dossier.docpipe import app as docpipe
from dossier.docpipe.fake_models import RESPONDERS
from dossier.llm import traced
from dossier.llm.fake import FakeProvider
from dossier.llm.provider import Prompt
from dossier.llm.traced import TracedProvider

ACTA = Path(__file__).parents[3] / "fixtures" / "synthetic" / "documents" / "30799900013-acta.pdf"
TRACE_ID = "0af7651916cd43dd8448eb211c80319c"
TRACEPARENT = f"00-{TRACE_ID}-b7ad6b7169203331-01"
IDENTIFYING = ["30799900013", "90000001", "90000002", "PEREYRA", "GOMEZ"]


@pytest.fixture
def recorded() -> Iterator[tuple[TestClient, InMemorySpanExporter, InMemoryMetricReader]]:
    exporter, reader = InMemorySpanExporter(), InMemoryMetricReader()
    tracers = TracerProvider()
    tracers.add_span_processor(SimpleSpanProcessor(RedactingSpanExporter(exporter)))
    telemetry: TelemetryConfig = {
        "tracer_provider": tracers,
        "meter_provider": MeterProvider(metric_readers=[reader]),
    }
    app = docpipe.create_app(TracedProvider(FakeProvider(RESPONDERS)), telemetry)
    with patch.object(traced, "tracer", tracers.get_tracer("llm")):
        yield TestClient(app), exporter, reader


def exported(spans: tuple[ReadableSpan, ...], reader: InMemoryMetricReader) -> str:
    data = reader.get_metrics_data()
    metrics = data.to_json() if data else ""
    return (
        json.dumps(
            [
                [
                    span.name,
                    dict(span.attributes or {}),
                    span.status.description,
                    [dict(e.attributes or {}) for e in span.events],
                ]
                for span in spans
            ],
            default=str,
        )
        + metrics
    )


def test_the_pipeline_joins_the_callers_trace_without_identifying_data(
    recorded: tuple[TestClient, InMemorySpanExporter, InMemoryMetricReader],
) -> None:
    client, exporter, reader = recorded

    response = httpx.Client.post(
        client,
        "/documents/extract",
        params={"document_type": "acta_designacion_autoridades", "as_of": "2026-12-01"},
        content=ACTA.read_bytes(),
        headers={"traceparent": TRACEPARENT},
    )

    assert response.status_code == 200
    assert "PEREYRA" in response.text
    spans = exporter.get_finished_spans()
    by_name: dict[str, Any] = {span.name: span for span in spans}
    assert set(by_name) == {"POST /documents/extract", "llm.complete"}
    assert {f"{span.context.trace_id:032x}" for span in spans if span.context} == {TRACE_ID}
    assert by_name["llm.complete"].attributes["dossier.llm.task"] == "extract"
    text = exported(spans, reader)
    assert "http.server.request.duration" in text
    assert not [value for value in IDENTIFYING if value in text]


def test_rejected_and_unmatched_requests_export_no_caller_input(
    recorded: tuple[TestClient, InMemorySpanExporter, InMemoryMetricReader],
) -> None:
    client, exporter, reader = recorded

    rejected = httpx.Client.post(
        client, "/documents/extract", params={"document_type": "PEREYRA"}, content=b"%PDF"
    )
    unmatched = httpx.Client.get(client, "/persons/90000001")

    assert (rejected.status_code, unmatched.status_code) == (422, 404)
    text = exported(exporter.get_finished_spans(), reader)
    assert "PEREYRA" not in text
    assert "90000001" not in text


class Failing:
    def complete(self, prompt: Prompt) -> NoReturn:
        raise RuntimeError(f"could not read\n  {prompt.input['text']}\n  90000001")


def test_a_failing_provider_exports_no_document_text() -> None:
    exporter, tracers = InMemorySpanExporter(), TracerProvider()
    tracers.add_span_processor(SimpleSpanProcessor(RedactingSpanExporter(exporter)))
    prompt = Prompt(
        task="extract", prompt_version="v1", input={"text": "JUAN CARLOS PEREYRA"}, output_schema={}
    )
    with patch.object(traced, "tracer", tracers.get_tracer("llm")), pytest.raises(RuntimeError):
        TracedProvider(Failing()).complete(prompt)

    (span,) = exporter.get_finished_spans()
    assert span.status.status_code is StatusCode.ERROR
    text = json.dumps(
        [
            dict(span.attributes or {}),
            span.status.description,
            [dict(e.attributes or {}) for e in span.events],
        ]
    )
    assert "PEREYRA" not in text
    assert "90000001" not in text
    assert "RuntimeError" in text
