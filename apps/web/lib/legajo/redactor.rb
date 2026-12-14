# Masks Argentine identifiers in free text before it leaves the process (logs, spans, errors).
# The OpenTelemetry collector applies the same patterns as a second line of defence.
module Legajo
  module Redactor
    MASK = "****".freeze
    PATTERNS = [
      /\b(?:20|23|24|27|30|33|34)-?\d{8}-?\d\b/, # CUIT / CUIL
      /\b\d{1,2}\.?\d{3}\.?\d{3}\b/              # DNI
    ].freeze

    def self.redact(text)
      PATTERNS.reduce(text.to_s) { |masked, pattern| masked.gsub(pattern, MASK) }
    end
  end
end
