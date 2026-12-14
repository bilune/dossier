# Re-check schedule after a source outage (ADR 0008): delays double from the base while their sum
# stays within the budget, six re-checks at the default 15 minutes.
module Recheck
  BUDGET = 24.hours
  REASON = "source_unavailable".freeze

  # When to re-check after `attempt` found the source unavailable; nil once the budget is spent.
  def self.next_run_at(attempt, evaluation, now: Time.current)
    return unless evaluation.reason_code == REASON

    base = Rails.configuration.x.recheck_base_delay
    now + (base * (2**(attempt - 1))) if base * ((2**attempt) - 1) <= BUDGET
  end
end
