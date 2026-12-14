require "rails_helper"

RSpec.describe TimersJob do
  let(:submission) { create(:submission) }
  let(:check_run) { CheckRun.find_by!(submission:, check_code: "business_existence") }

  before { SubmissionRun.start!(submission) }

  def outage!
    complete_task(tax_status_task(submission), outcome: "unavailable")
    complete_other_tasks
    ConnectorResultsJob.perform_now
  end

  it "re-checks an unverified check after 15 minutes with a new task" do
    outage!
    expect(check_run.reload).to have_attributes(outcome: "unverified", reason_code: "source_unavailable",
                                                next_run_at: be_within(1.second).of(15.minutes.from_now))

    travel 15.minutes + 1.second
    described_class.perform_now

    expect(check_run.reload).to have_attributes(state: "running", attempt: 2, next_run_at: nil)
    expect(check_run.connector_tasks.order(:created_at).pluck(:run_generation, :status)).to eq([ [ 1, "done" ], [ 2, "pending" ] ])
  end

  it "doubles the delay and stops after six re-checks" do
    delays = []
    7.times do
      outage!
      next_run_at = check_run.reload.next_run_at or break
      delays << (next_run_at - Time.current).round
      travel_to(next_run_at + 1.second)
      described_class.perform_now
    end

    expect(delays).to eq([ 15, 30, 60, 120, 240, 480 ].map { it.minutes.to_i })
    expect(check_run).to have_attributes(attempt: 7, outcome: "unverified", next_run_at: nil)
  end

  it "drops timers when the case ends on a hard fact" do
    complete_task(tax_status_task(submission), outcome: "unavailable")
    complete_task(ConnectorTask.find_by!(capability: "tax.apocryphal"), outcome: "ok", facts: { "tax.apocryphal" => true })
    complete_other_tasks
    ConnectorResultsJob.perform_now

    expect(submission.reload.status).to eq("rejected")
    expect(CheckRun.with_timer).to be_empty
  end

  it "completes a task nobody claimed past its deadline as unavailable" do
    travel ConnectorTask::DEADLINE + described_class::CLAIM_GRACE + 1.second
    described_class.perform_now
    ConnectorResultsJob.perform_now

    expect(ConnectorTask.where(run_generation: 1)).to all(have_attributes(status: "done", outcome: "unavailable"))
    expect(check_run.reload).to have_attributes(outcome: "unverified", reason_code: "source_unavailable")
    expect(submission.reload.status).to eq("pending_rfi")
  end

  it "leaves tasks within their deadline alone" do
    travel ConnectorTask::DEADLINE
    described_class.perform_now

    expect(ConnectorTask.where(status: "pending").count).to eq(5)
  end

  it "expires an unanswered RFI and routes the case to review", :aggregate_failures do
    submission = create(:submission)
    SubmissionRun.start!(submission)
    complete_task(tax_status_task(submission), outcome: "ok", status: "active")
    complete_other_tasks
    ConnectorResultsJob.perform_now
    rfi = Rfi.sole

    travel_to(rfi.expires_at - 1.second) { described_class.perform_now }
    expect(rfi.reload.status).to eq("open")
    travel_to(rfi.expires_at + 1.second) { described_class.perform_now }
    expect(rfi.reload).to have_attributes(status: "expired", expired_at: be_present)
    expect(submission.reload.status).to eq("needs_review")
  end
end
