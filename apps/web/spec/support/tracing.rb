require "opentelemetry/sdk"

# Spans recorded in memory, so specs can assert that one trace spans a run.
SPAN_EXPORTER = OpenTelemetry::SDK::Trace::Export::InMemorySpanExporter.new
OpenTelemetry::SDK.configure do |config|
  config.add_span_processor(OpenTelemetry::SDK::Trace::Export::SimpleSpanProcessor.new(SPAN_EXPORTER))
end

RSpec.configure do |config|
  config.before { SPAN_EXPORTER.reset }
end
