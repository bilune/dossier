require "rails_helper"

RSpec.describe InvariantCheckJob do
  let(:submission) { create(:submission) }

  before { SubmissionRun.start!(submission) }

  it "leaves a case that waits on tasks alone" do
    described_class.perform_now

    expect(submission.reload).to have_attributes(status: "processing", repaired_at: nil)
  end

  it "decides a case whose checks all completed without a decision" do
    complete_other_tasks
    ConnectorTask.update_all(collected_at: Time.current)
    submission.check_runs.running.find_each { it.complete!(outcome: "pass", reason_code: nil, evidence_refs: []) }

    described_class.perform_now

    expect(submission.reload).to have_attributes(status: "pending_rfi", repaired_at: be_present)
  end

  it "dispatches tasks for a running check that has none" do
    check_run = submission.check_runs.find_by!(check_code: "business_existence")
    ConnectorTask.where(check_run:).delete_all
    ConnectorTask.where.not(check_run:).update_all(status: "done", outcome: "not_found", collected_at: Time.current)

    described_class.perform_now

    task = check_run.current_tasks.sole
    expect(task).to have_attributes(capability: "entity.tax_status", status: "pending")
    expect(task.trace_context["traceparent"].split("-")[1]).to eq(submission.reload.trace_context["traceparent"].split("-")[1])
  end

  it "reports a case found stuck again after a repair" do
    submission.update!(repaired_at: 1.hour.ago)
    ConnectorTask.update_all(status: "done", outcome: "not_found", collected_at: Time.current)
    allow(Rails.logger).to receive(:error)

    described_class.perform_now

    expect(Rails.logger).to have_received(:error).with(/stuck_case_recurring/)
  end

  it "routes a case waiting on no open RFI to review" do
    submission = create(:submission, status: "pending_rfi", policy_id: "pol_ar_default", pack_version: "0.3.0")
    described_class.perform_now

    expect(submission.reload).to have_attributes(status: "needs_review", repaired_at: be_present)
  end
end
