require "rails_helper"

RSpec.describe "GET /v1/submissions/{id}/checks" do
  let(:tenant) { create(:tenant) }
  let(:submission) { create(:submission, tenant:) }

  it "lists the planned checks" do
    SubmissionRun.start!(submission)
    get "/v1/submissions/#{submission.public_id}/checks", headers: api_headers(tenant)

    expect(response).to have_http_status(:ok)
    assert_response_schema_confirm(200)
    checks = response.parsed_body["data"].index_by { it["code"] }
    expect(checks.fetch("business_existence")).to include("state" => "running", "outcome" => nil, "attempt" => 1)
    expect(checks.fetch("document_dni")).to include("state" => "completed", "outcome" => "fail",
                                                    "reason_code" => "document_missing")
  end

  it "answers 404 for another tenant's submission" do
    get "/v1/submissions/#{create(:submission).public_id}/checks", headers: api_headers(tenant)

    expect(response).to have_http_status(:not_found)
  end
end
