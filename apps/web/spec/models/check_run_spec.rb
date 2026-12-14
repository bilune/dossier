require "rails_helper"

RSpec.describe CheckRun do
  let(:submission) { create(:submission) }
  let(:check_run) { described_class.create!(tenant_id: submission.tenant_id, submission:, check_code: "business_existence", state: "running") }

  it "completes a running check and restarts it as a new attempt" do
    check_run.complete!(outcome: "unverified", reason_code: "source_unavailable", evidence_refs: [], next_run_at: 1.hour.from_now)
    check_run.restart!

    expect(check_run.reload).to have_attributes(state: "running", attempt: 2, next_run_at: nil, outcome: nil,
                                                reason_code: nil, completed_at: nil)
  end

  it "refuses to complete a check twice or restart a running one" do
    check_run.complete!(outcome: "pass", reason_code: nil, evidence_refs: [])

    expect { check_run.complete!(outcome: "fail", reason_code: nil, evidence_refs: []) }.to raise_error(CheckRun::IllegalTransition)
    check_run.restart!
    expect { check_run.restart! }.to raise_error(CheckRun::IllegalTransition)
  end
end
