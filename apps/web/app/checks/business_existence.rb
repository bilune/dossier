# Does the business exist and is it active, according to the tax authority's registration record?
module BusinessExistence
  CODE = "business_existence".freeze
  CAPABILITY = "entity.tax_status".freeze
  SOURCE_FAILURES = %w[unavailable rate_limited].freeze

  Evaluation = Data.define(:outcome, :reason_code)

  # `status_fact` is nil when the task produced no entity.status fact.
  def self.evaluate(task_outcome, status_fact)
    case [ task_outcome, status_fact&.value ]
    in [ "ok", "active" ] then Evaluation.new("pass", nil)
    in [ "ok", "inactive" ] then Evaluation.new("fail", "entity_inactive")
    in [ "ok", _ ] then Evaluation.new("unverified", "status_unknown")
    in [ "not_found", _ ] then Evaluation.new("fail", "entity_not_found")
    in [ String => outcome, _ ] if SOURCE_FAILURES.include?(outcome) then Evaluation.new("unverified", "source_unavailable")
    else Evaluation.new("unverified", "source_error")
    end
  end
end
