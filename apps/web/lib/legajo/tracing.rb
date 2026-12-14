require "opentelemetry"

module Legajo
  # W3C trace context across the boundaries a submission run crosses: request, connector task row,
  # collector job (c4.md §7.1).
  module Tracing
    def self.tracer = OpenTelemetry.tracer_provider.tracer("legajo.web")

    # The current context as a carrier for a connector task's trace_context column.
    def self.carrier
      {}.tap { OpenTelemetry.propagation.inject(it) }
    end

    def self.in_span_from(carrier, name, attributes = {}, &)
      OpenTelemetry::Context.with_current(OpenTelemetry.propagation.extract(carrier)) do
        tracer.in_span(name, attributes:, &)
      end
    end
  end
end
