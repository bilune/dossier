module ReviewCase
  # A case the rules left for a person: one check passed, the DNI missing, a re-check pending.
  def review_case(submission)
    submission.update!(status: "needs_review", policy_id: "pol_ar_default", pack_version: "0.3.0", reference_date: Date.current)
    { "business_existence" => [ "pass", nil ], "document_dni" => [ "fail", "document_missing" ] }.each do |code, (outcome, reason_code)|
      CheckRun.create!(tenant_id: submission.tenant_id, submission:, check_code: code, state: "completed", outcome:, reason_code:)
    end
    submission.check_runs.find_by!(check_code: "business_existence").update!(next_run_at: 1.hour.from_now)
    create(:decision, submission:, blockers: %w[document_dni])
    submission
  end
end

RSpec.configure do |config|
  config.include ReviewCase
end
