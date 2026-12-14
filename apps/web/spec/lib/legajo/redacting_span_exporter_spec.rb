require "rails_helper"

RSpec.describe Legajo::RedactingSpanExporter do
  it "is the only way spans leave the process when no endpoint is set", :aggregate_failures do
    expect(ENV.fetch("OTEL_EXPORTER_OTLP_ENDPOINT", "")).to be_empty
    processors = OpenTelemetry.tracer_provider.instance_variable_get(:@span_processors)
    exporters = processors.map { it.instance_variable_get(:@exporter) || it.instance_variable_get(:@span_exporter) }

    expect(exporters).to be_present
    expect(exporters).to all(be_a(described_class))
  end
end
