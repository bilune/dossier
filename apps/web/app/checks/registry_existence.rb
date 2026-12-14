# Is the business in the national companies registry? Provincial companies may be missing from it,
# so a missing record is a red flag rather than a failure (argentina.md §1.2).
module RegistryExistence
  CAPABILITY = "entity.registration".freeze

  def self.evaluate(inputs)
    input = inputs.fetch(CAPABILITY)
    case input.outcome
    when "ok" then input.facts.any? ? CheckEvaluation.pass : CheckEvaluation.unverified("status_unknown")
    when "not_found" then CheckEvaluation.warn("registry_record_missing")
    else CheckEvaluation.source_failure(input.outcome)
    end
  end
end
