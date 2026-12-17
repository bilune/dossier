require "opentelemetry/sdk"
require "opentelemetry/exporter/otlp"
require "opentelemetry/instrumentation/all"
require_relative "../../lib/dossier/redactor"
require_relative "../../lib/dossier/redacting_span_exporter"

# Instrumented everywhere, so specs see the spans production would export; spans leave the process
# only through the redacting exporter, and only when an endpoint is configured.
# Without a processor of ours the SDK would install its own unredacted exporter to localhost:4318.
ENV["OTEL_TRACES_EXPORTER"] = "none" if ENV["OTEL_EXPORTER_OTLP_ENDPOINT"].blank?
OpenTelemetry::SDK.configure do |config|
  config.service_name = ENV.fetch("OTEL_SERVICE_NAME", "dossier-web")
  config.use_all
  if ENV["OTEL_EXPORTER_OTLP_ENDPOINT"].present?
    exporter = Dossier::RedactingSpanExporter.new(OpenTelemetry::Exporter::OTLP::Exporter.new)
    config.add_span_processor(OpenTelemetry::SDK::Trace::Export::BatchSpanProcessor.new(exporter))
  end
end
