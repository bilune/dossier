# Decides a case whose checks are all completed with the pack and policy its run pinned, and records
# the decision (c4.md §4.4). The evaluation time is kept to the second, so the record replays it
# exactly. Checks that settled to the same inputs as the last decision keep that decision: nothing is
# recorded and nil is returned.
module CaseDecider
  def self.decide!(submission, check_runs, now: Time.current)
    pack = submission.pinned_pack
    policy = pack.policy(submission.policy_id)
    checks = check_runs.sort_by(&:check_code).to_h do
      [ it.check_code, { "outcome" => it.outcome, "reason_code" => it.reason_code, "inputs" => it.evaluated_inputs } ]
    end
    checks = JSON.parse(checks.to_json)
    last = submission.decisions.order(:created_at).last
    return if last&.inputs_sha256 == Decision.inputs_sha256(checks)

    evaluated_at = now.utc.floor
    rfi_allowed = submission.rfis.count < policy.rfi_max_rounds
    decided = pack.rule_pack.decide(checks:, auto_approve: policy.auto_approve, evaluated_at:, rfi_allowed:)
    Decision.create!(
      tenant_id: submission.tenant_id, submission:, outcome: decided.outcome, rule_pack: pack.rule_pack.version,
      pack_version: pack.version, policy_id: policy.id, policy_version: policy.version, auto_approve: policy.auto_approve,
      rfi_allowed:, evaluated_at:, checks:, inputs_sha256: Decision.inputs_sha256(checks), blockers: decided.blockers,
      rfi_items: decided.rfi_items, created_at: now
    )
  end
end
