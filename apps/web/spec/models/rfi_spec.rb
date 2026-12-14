require "rails_helper"

RSpec.describe Rfi do
  let(:submission) { create(:submission) }

  def review_case
    submission.update!(status: "needs_review", policy_id: "pol_ar_default", pack_version: "0.2.0")
    { "business_existence" => [ "pass", nil ], "document_dni" => [ "fail", "document_missing" ] }.each do |code, (outcome, reason_code)|
      CheckRun.create!(tenant_id: submission.tenant_id, submission:, check_code: code, state: "completed", outcome:, reason_code:)
    end
  end

  it "lets an analyst ask for a check's gap on a case in review", :aggregate_failures do
    review_case
    described_class.open_for_checks!(submission, checks: %w[document_dni])

    expect(submission.reload.status).to eq("pending_rfi")
    expect(described_class.sole).to have_attributes(opened_by: "analyst", decision: nil,
                                                    items: [ include("code" => "rfi.document_missing", "check" => "document_dni") ])
    expect(described_class.sole.expires_at).to be_within(1.second).of(7.days.from_now)
  end

  it "refuses an analyst request outside review or for a check with nothing to ask", :aggregate_failures do
    expect { described_class.open_for_checks!(submission, checks: %w[document_dni]) }.to raise_error(Rfi::InvalidRequest, /pending/)
    review_case
    expect { described_class.open_for_checks!(submission, checks: %w[business_existence]) }.to raise_error(Rfi::InvalidRequest, /nothing to request/)
    expect { described_class.open_for_checks!(submission, checks: %w[watchlists]) }.to raise_error(Rfi::InvalidRequest, /no check/)
  end

  it "keeps one open RFI per submission" do
    review_case
    described_class.open_for_checks!(submission, checks: %w[document_dni])

    expect { described_class.open!(submission, items: [], opened_by: "analyst") }.to raise_error(ActiveRecord::RecordNotUnique)
  end
end
