module Dossier
  # Masks identifiers in span names, attributes and events before they leave the process (ADR 0009).
  # Query strings, request paths that matched no route, exception messages and stack traces (which
  # repeat the message) can carry names a pattern cannot recognise, so they are dropped. The
  # collector masks identifiers again as a second line of defence.
  class RedactingSpanExporter
    DROPPED_KEYS = %w[url.query url.full http.url exception.message exception.stacktrace].freeze
    PATH_KEYS = %w[url.path http.target].freeze

    def initialize(exporter)
      @exporter = exporter
    end

    def export(spans, timeout: nil) = @exporter.export(spans.map { redact(it) }, timeout:)
    def force_flush(timeout: nil) = @exporter.force_flush(timeout:)
    def shutdown(timeout: nil) = @exporter.shutdown(timeout:)

    private

    def redact(span)
      span.dup.tap do |copy|
        copy.name = Redactor.redact(span.name)
        copy.attributes = attributes(span.attributes)
        copy.events = span.events&.map { it.class.new(name: it.name, attributes: attributes(it.attributes), timestamp: it.timestamp) }
      end
    end

    def attributes(attributes)
      return if attributes.nil?

      attributes.except(*DROPPED_KEYS).to_h do |key, value|
        [ key, PATH_KEYS.include?(key) ? attributes.fetch("http.route", Redactor::MASK) : value(value) ]
      end
    end

    def value(value)
      case value
      when String then Redactor.redact(value)
      when Array then value.map { it.is_a?(String) ? Redactor.redact(it) : it }
      else value
      end
    end
  end
end
