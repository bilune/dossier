module Legajo
  # Masks identifiers in span names, attributes and events before they leave the process, and drops
  # query strings, which can carry names a pattern cannot recognise (ADR 0009). The collector masks
  # identifiers again as a second line of defence.
  class RedactingSpanExporter
    QUERY_KEYS = %w[url.query].freeze
    URL_KEYS = %w[http.target http.url url.full].freeze
    MASKED_QUERY = "?#{Redactor::MASK}".freeze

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
      attributes&.to_h do |key, value|
        [ key, QUERY_KEYS.include?(key) ? Redactor::MASK : value(key, value) ]
      end
    end

    def value(key, value)
      case value
      when String then Redactor.redact(URL_KEYS.include?(key) ? value.sub(/\?.*\z/m, MASKED_QUERY) : value)
      when Array then value.map { it.is_a?(String) ? Redactor.redact(it) : it }
      else value
      end
    end
  end
end
