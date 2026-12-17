"""OpenTelemetry traces and metrics; both export only when an endpoint is configured, spans through
the redacting exporter."""

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from dossier.common.span_redaction import RedactingSpanExporter

# Short enough that a local dashboard follows a demo run as it happens.
METRIC_EXPORT_MILLIS = 10_000


def configure(service_name: str, endpoint: str | None) -> None:
    if not endpoint:
        return
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    exporter = RedactingSpanExporter(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces"))
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(endpoint=f"{endpoint}/v1/metrics"), export_interval_millis=METRIC_EXPORT_MILLIS
    )
    metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=[reader]))


def flush_metrics() -> None:
    """Exports the current metric values now instead of at the next periodic export."""
    provider = metrics.get_meter_provider()
    if isinstance(provider, MeterProvider):
        provider.force_flush()
