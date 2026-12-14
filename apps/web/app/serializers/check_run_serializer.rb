module CheckRunSerializer
  def self.call(check_run)
    {
      code: check_run.check_code,
      state: check_run.state,
      outcome: check_run.outcome,
      reason_code: check_run.reason_code,
      attempt: check_run.attempt,
      next_run_at: check_run.next_run_at&.iso8601(6),
      evidence: check_run.evidence_refs
    }
  end
end
