# Does the business exist and is it active, according to the tax authority's registration record?
module BusinessExistence
  CAPABILITY = "entity.tax_status".freeze

  # Only a single status about the submission's own CUIT counts; anything else leaves it unknown.
  def self.evaluate(inputs)
    input = inputs.fetch(CAPABILITY)
    case [ input.outcome, input.values("entity.status") ]
    in [ "ok", [ "active" ] ] then CheckEvaluation.pass
    in [ "ok", [ "inactive" ] ] then CheckEvaluation.fail("entity_inactive")
    in [ "ok", _ ] then CheckEvaluation.unverified("status_unknown")
    in [ "not_found", _ ] then CheckEvaluation.fail("entity_not_found")
    else CheckEvaluation.source_failure(input.outcome)
    end
  end
end
