require "rails_helper"

RSpec.describe "GET /v1/submissions/{id}/history" do
  let(:tenant) { create(:tenant) }
  let(:submission) { create(:submission, tenant:) }

  def run_without_documents
    SubmissionRun.start!(submission)
    complete_task(tax_status_task(submission), outcome: "ok", status: "active")
    complete_other_tasks
    ConnectorResultsJob.perform_now
  end

  it "shows the decisions, the RFI opened and answered, and each status change in order", :aggregate_failures do
    run_without_documents
    SubmissionRun.answer_rfi!(submission, [ create(:document, :extracted, submission:, document_type: "estatuto").public_id ])
    get "/v1/submissions/#{submission.public_id}/history", headers: api_headers(tenant)

    assert_response_schema_confirm(200)
    events = response.parsed_body["data"]
    expect(events.map { [ it["type"], it["status"] || it["outcome"] ] }).to eq(
      [ [ "status_changed", "processing" ], [ "decision", "pending_rfi" ], [ "rfi_opened", nil ], [ "status_changed", "pending_rfi" ],
        [ "rfi_answered", nil ], [ "status_changed", "processing" ], [ "decision", "pending_rfi" ], [ "rfi_opened", nil ],
        [ "status_changed", "pending_rfi" ] ]
    )
    expect(events.find { it["type"] == "decision" }["checks"]["business_existence"]).to eq("outcome" => "pass", "reason_code" => nil)
    expect(events.find { it["type"] == "rfi_opened" }["items"]).to include("rfi.document_missing")
  end

  it "answers 404 for another tenant's submission" do
    get "/v1/submissions/#{submission.public_id}/history", headers: api_headers(create(:tenant))
    expect(response).to have_http_status(:not_found)
  end
end
