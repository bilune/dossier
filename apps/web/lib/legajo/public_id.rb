module Legajo
  # Typed public IDs: a resource prefix followed by the row's UUID without hyphens.
  module PublicId
    HEX = /\A\h{32}\z/

    def self.generate(prefix, uuid)
      "#{prefix}_#{uuid.delete('-')}"
    end

    # Returns the UUID, or nil when the ID is malformed or carries another prefix.
    def self.parse(prefix, public_id)
      hex = public_id.to_s.delete_prefix("#{prefix}_")
      return unless public_id.to_s.start_with?("#{prefix}_") && hex.match?(HEX)

      hex.downcase.unpack("a8a4a4a4a12").join("-")
    end
  end
end
