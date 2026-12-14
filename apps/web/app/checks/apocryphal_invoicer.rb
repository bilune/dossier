# Is the business on the tax authority's list of apocryphal invoicers?
module ApocryphalInvoicer
  CAPABILITY = "tax.apocryphal".freeze

  def self.evaluate(inputs)
    input = inputs.fetch(CAPABILITY)
    case [ input.outcome, input.values("tax.apocryphal") ]
    in [ "ok", [ true ] ] then CheckEvaluation.fail("apocryphal_listed")
    in [ "ok", [ false ] ] | [ "not_found", _ ] then CheckEvaluation.pass
    in [ "ok", _ ] then CheckEvaluation.unverified("status_unknown")
    else CheckEvaluation.source_failure(input.outcome)
    end
  end
end
