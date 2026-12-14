module Derivations
  # Screening needs the company's name; the people screened are the check's inputs.
  module Watchlists
    def self.call(context)
      { "entity_name" => CasePeople.entity_name(context) ? "present" : "missing" }
    end
  end
end
