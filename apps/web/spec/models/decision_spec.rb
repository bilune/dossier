require "rails_helper"

RSpec.describe Decision do
  let(:submission) { create(:submission) }

  def decide_case(active: true)
    SubmissionRun.start!(submission)
    complete_task(tax_status_task(submission), outcome: "ok", status: active ? "active" : "inactive")
    complete_other_tasks
    ConnectorResultsJob.perform_now
    described_class.where(submission:).sole
  end

  it "records the rule pack, policy, evaluation time and every check's inputs" do
    decision = decide_case

    expect(decision).to have_attributes(outcome: "pending_rfi", rule_pack: "ar/rules@0.2", policy_id: "pol_ar_default",
                                        policy_version: 2, auto_approve: false, pack_version: "0.2.0")
    expect(decision.checks.keys).to match_array(submission.check_runs.pluck(:check_code))
    expect(decision.checks.dig("business_existence", "inputs", "inputs", "entity.tax_status", "facts", 0, "value")).to eq("active")
  end

  it "replays to the same outcome after the facts table changed" do
    decision = decide_case(active: false)
    Fact.update_all(value: "active")

    replay = decision.replay
    expect(replay.outcome).to eq("rejected")
    expect(replay).to be_matches(decision)
  end

  it "refuses to replay with another rule pack version or altered inputs" do
    decision = decide_case
    expect { decision.dup.tap { it.rule_pack = "ar/rules@0.9" }.replay }.to raise_error(Decision::ReplayRefused, /ar\/rules@0.9/)
    expect { decision.dup.tap { it.pack_version = "0.9.0" }.replay }.to raise_error(Decision::ReplayRefused, /0.9.0/)
    decision.checks["business_existence"]["inputs"]["inputs"]["entity.tax_status"]["outcome"] = "not_found"
    expect { decision.replay }.to raise_error(Decision::ReplayRefused, /inputs changed/)
  end

  it "refuses to replay a record with a check recorded without inputs" do
    decision = decide_case
    checks = decision.checks.deep_dup.tap { it["credit_signal"]["inputs"] = nil }
    incomplete = decision.dup.tap { it.assign_attributes(checks:, inputs_sha256: described_class.inputs_sha256(checks)) }

    expect { incomplete.replay }.to raise_error(Decision::ReplayRefused, /credit_signal/)
  end

  it "records nothing new when the checks settle to the inputs already decided", :aggregate_failures do
    decision = decide_case
    SubmissionRun.expire_rfi!(submission, Rfi.sole)
    events = OutboxEvent.count
    SubmissionRun.advance!(submission)

    expect(described_class.where(submission:).pluck(:id)).to eq([ decision.id ])
    expect([ Rfi.count, OutboxEvent.count, submission.reload.status ]).to eq([ 1, events, "needs_review" ])
  end

  it "cannot be changed once recorded" do
    expect { decide_case.update!(outcome: "approved") }.to raise_error(ActiveRecord::ReadOnlyRecord)
  end

  it "carries RFI items for the case's gaps" do
    expect(decide_case.rfi_items.pluck("code")).to include("rfi.document_missing")
  end
end
