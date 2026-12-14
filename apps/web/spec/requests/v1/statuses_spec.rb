require "rails_helper"

RSpec.describe "PUT /v1/submissions/{id}/status" do
  let(:tenant) { create(:tenant) }
  let(:submission) { create(:submission, tenant:) }

  def decide(body, headers: api_headers(tenant))
    put "/v1/submissions/#{submission.public_id}/status", params: body.to_json, headers:
  end

  it "approves a case in review and lists the review in the history", :aggregate_failures do
    review_case(submission)
    decide({ status: "approved", reason: "Documents checked by hand", reviewer: "Ana" })

    assert_response_schema_confirm(200)
    expect(response.parsed_body["status"]).to eq("approved")

    get "/v1/submissions/#{submission.public_id}/history", headers: api_headers(tenant)
    assert_response_schema_confirm(200)
    events = response.parsed_body["data"].last(2)
    expect(events.first).to include("type" => "review", "action" => "approve", "reason" => "Documents checked by hand",
                                    "reviewer" => "Ana", "channel" => "api")
    expect(events.last).to include("type" => "status_changed", "status" => "approved")
  end

  it "answers 409 for a case that is not in review", :aggregate_failures do
    decide({ status: "rejected", reason: "Too early" })

    assert_response_schema_confirm(409)
    expect(submission.reload.status).to eq("pending")
  end

  it "answers 422 without a reason or with another status", :aggregate_failures do
    review_case(submission)
    decide({ status: "approved" })
    assert_response_schema_confirm(422)
    decide({ status: "processing", reason: "x" })
    assert_response_schema_confirm(422)
    decide({ status: "approved", reason: "   " })
    assert_response_schema_confirm(422)
    decide({ status: "approved", reason: "a\u0000b" })
    assert_response_schema_confirm(422)
    expect(submission.reload.status).to eq("needs_review")
  end

  it "answers 404 for another tenant's submission" do
    review_case(submission)
    decide({ status: "approved", reason: "x" }, headers: api_headers(create(:tenant)))
    expect(response).to have_http_status(:not_found)
  end
end
