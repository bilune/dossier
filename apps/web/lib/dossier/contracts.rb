require "json_schemer"

module Dossier
  # JSON Schemas shared with the Python data plane (ADR 0012).
  module Contracts
    DIRECTORY = File.expand_path("../../../../contracts/schemas", __dir__)

    def self.schema(name)
      JSONSchemer.schema(Pathname.new(File.join(DIRECTORY, "#{name}.json")))
    end
  end
end
