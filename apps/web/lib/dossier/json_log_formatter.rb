module Dossier
  class JsonLogFormatter < ::Logger::Formatter
    def call(severity, time, _progname, message)
      entry = { time: time.utc.iso8601(3), level: severity, message: Redactor.redact(text(message)) }
      span_context = OpenTelemetry::Trace.current_span.context
      if span_context.valid?
        entry[:trace_id] = span_context.hex_trace_id
        entry[:span_id] = span_context.hex_span_id
      end
      "#{entry.to_json}\n"
    end

    private

    def text(message)
      message.is_a?(Exception) ? "#{message.class}: #{message.message}" : message.to_s
    end
  end
end
