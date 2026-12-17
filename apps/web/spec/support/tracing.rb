require "opentelemetry/sdk"

# Spans recorded in memory as the redacting exporter would send them, so specs can assert that one
# trace spans a run and that nothing identifying leaves the process.
SPAN_EXPORTER = OpenTelemetry::SDK::Trace::Export::InMemorySpanExporter.new
OpenTelemetry.tracer_provider.add_span_processor(
  OpenTelemetry::SDK::Trace::Export::SimpleSpanProcessor.new(Dossier::RedactingSpanExporter.new(SPAN_EXPORTER))
)

RSpec.configure do |config|
  config.before { SPAN_EXPORTER.reset }
end
