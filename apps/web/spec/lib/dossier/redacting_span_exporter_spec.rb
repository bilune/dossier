require "rails_helper"

RSpec.describe Dossier::RedactingSpanExporter do
  it "is the only way spans leave the process, with or without an endpoint", :aggregate_failures do
    processors = OpenTelemetry.tracer_provider.instance_variable_get(:@span_processors)
    exporters = processors.map { it.instance_variable_get(:@exporter) || it.instance_variable_get(:@span_exporter) }

    expect(exporters).to be_present
    expect(exporters).to all(be_a(described_class))
  end
end
