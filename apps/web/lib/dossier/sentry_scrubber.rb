# Masks identifiers in the parts of a Sentry event that carry free text: the message and every
# exception value, chained exceptions included.
module Dossier
  module SentryScrubber
    def self.call(event)
      event.message = Redactor.redact(event.message) if event.message
      Array(event.exception&.values).each { |exception| exception.value = Redactor.redact(exception.value) }
      event
    end
  end
end
