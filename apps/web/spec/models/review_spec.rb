require "rails_helper"

RSpec.describe Review do
  let(:submission) { create(:submission) }

  def record(action, reason: "Checked the registry by phone", **options)
    described_class.record!(submission, action:, reason:, reviewer: "Ana", channel: "console", **options)
  end

  it "approves a case in review, emits the status event and cancels re-checks", :aggregate_failures do
    review_case(submission)
    review = record("approve")

    expect(submission.reload.status).to eq("approved")
    expect(review).to have_attributes(action: "approve", reviewer: "Ana", previous_status: "needs_review", rfi: nil)
    expect(OutboxEvent.where(event_type: "submission.status_updated").last.payload.dig("data", "previous_status")).to eq("needs_review")
    expect(submission.check_runs.with_timer).to be_empty
    expect { review.update!(reason: "changed") }.to raise_error(ActiveRecord::ReadOnlyRecord)
  end

  it "rejects a case in review" do
    review_case(submission)
    record("reject")
    expect(submission.reload.status).to eq("rejected")
  end

  it "requests information for chosen checks through an analyst RFI", :aggregate_failures do
    review_case(submission)
    review = record("request_information", checks: [ "document_dni", "" ])

    expect(submission.reload.status).to eq("pending_rfi")
    expect(review.rfi).to have_attributes(opened_by: "analyst", status: "open")
  end

  it "refuses a case that is not waiting for review and changes nothing", :aggregate_failures do
    expect { record("approve") }.to raise_error(Review::NotReviewable, /pending/)
    expect(submission.reload.status).to eq("pending")
    expect(described_class.count).to eq(0)
  end

  it "keeps a re-check that was in flight from scheduling another on the decided case", :aggregate_failures do
    review_case(submission)
    check_run = submission.check_runs.find_by!(check_code: "business_existence")
    check_run.update!(state: "running", outcome: nil, next_run_at: nil)
    record("approve")
    allow(CheckEvaluator).to receive(:call).and_return(
      CheckEvaluator::Result.new(Dossier::RulePack::Evaluation.new("unverified", "source_unavailable"), {}, [])
    )
    SubmissionRun.advance!(submission)

    expect(check_run.reload).to have_attributes(state: "completed", next_run_at: nil)
  end

  it "refuses a null byte in the reason" do
    review_case(submission)
    expect { record("approve", reason: "a\u0000b") }.to raise_error(Review::Invalid)
  end

  it "refuses an action without a reason or with nothing to request", :aggregate_failures do
    review_case(submission)
    expect { described_class.record!(submission, action: "approve", reason: "  ", reviewer: "Ana", channel: "api") }
      .to raise_error(Review::Invalid, /Reason/)
    expect { record("request_information", checks: %w[business_existence]) }.to raise_error(Review::Invalid, /nothing to request/)
    expect(submission.reload.status).to eq("needs_review")
  end
end
