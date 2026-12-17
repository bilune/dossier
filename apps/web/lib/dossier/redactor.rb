# Masks Argentine identifiers in free text before it leaves the process (logs, spans, errors).
# The OpenTelemetry collector applies the same patterns as a second line of defence.
module Dossier
  module Redactor
    MASK = "****".freeze
    PATTERNS = [
      # An identifier after a percent-encoded colon (ar.dni%3A90000001): the hex digit before it
      # defeats the word boundaries below.
      /%3A[\d.-]{7,13}\b/i,
      /\b(?:20|23|24|27|30|33|34)-?\d{8}-?\d\b/, # CUIT / CUIL
      /\b\d{1,2}\.?\d{3}\.?\d{3}\b/              # DNI
    ].freeze

    def self.redact(text)
      PATTERNS.reduce(text.to_s) { |masked, pattern| masked.gsub(pattern, MASK) }
    end
  end
end
