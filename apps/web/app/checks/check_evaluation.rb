# A check's outcome and reason code (api-model.md "Checks and policies").
CheckEvaluation = Data.define(:outcome, :reason_code)

class CheckEvaluation
  SEVERITY = %w[pass warn unverified fail].freeze
  SOURCE_UNAVAILABLE = %w[unavailable rate_limited].freeze

  def self.pass = new("pass", nil)
  def self.fail(reason_code) = new("fail", reason_code)
  def self.warn(reason_code) = new("warn", reason_code)
  def self.unverified(reason_code) = new("unverified", reason_code)

  # A task that did not answer: an outage is re-checked later (ADR 0008), anything else is an error.
  def self.source_failure(task_outcome)
    unverified(SOURCE_UNAVAILABLE.include?(task_outcome) ? "source_unavailable" : "source_error")
  end

  def self.worst(evaluations) = evaluations.max_by { SEVERITY.index(it.outcome) }
end
