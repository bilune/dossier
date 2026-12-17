require "opentelemetry"

module Dossier
  # W3C trace context across the boundaries a submission run crosses: request, connector task row,
  # extraction job, document pipeline and timers (c4.md §7.1).
  module Tracing
    def self.tracer = OpenTelemetry.tracer_provider.tracer("dossier.web")

    # The current context as a carrier for a trace_context column or HTTP headers.
    def self.carrier
      {}.tap { OpenTelemetry.propagation.inject(it) }
    end

    # Runs the block in a span of the carrier's trace. The span that was current, a job's or a
    # request's own, is linked, so either trace leads to the other.
    def self.in_span_from(carrier, name, attributes = {}, &)
      current = OpenTelemetry::Trace.current_span.context
      links = [ OpenTelemetry::Trace::Link.new(current) ] if current.valid?
      OpenTelemetry::Context.with_current(OpenTelemetry.propagation.extract(carrier.to_h)) do
        tracer.in_span(name, attributes:, links:, &)
      end
    end
  end
end
