require "rails_helper"

RSpec.describe "Review console" do
  let(:tenant) { create(:tenant) }
  let(:submission) { review_case(create(:submission, tenant:)) }
  let(:issued) { ApiKey.issue!(tenant:) }

  def sign_in(token = issued.last, reviewer: "Ana Analyst")
    post "/console/sign_in", params: { api_key: token, reviewer: }
  end

  def document_fact(document, span)
    Fact.create!(subject: "ar.cuit:#{submission.tax_id}", field: "entity.legal_name", value: "PAMPA SUR SRL", scope: "tenant",
                 tenant_id: tenant.id, source: "docpipe", confidence: 0.9, observed_at: Time.current, recorded_at: Time.current,
                 document:, document_span: span)
  end

  it "asks for a sign-in and refuses a wrong key or a missing name", :aggregate_failures do
    get "/console"
    expect(response).to redirect_to("/console/sign_in")
    sign_in("lgj_wrong")
    expect(response).to have_http_status(:unprocessable_content)
    sign_in(reviewer: " ")
    expect(response).to have_http_status(:unprocessable_content)
  end

  it "lists the tenant's cases waiting for review and only those", :aggregate_failures do
    submission
    other = review_case(create(:submission, tenant: create(:tenant), tax_id: "30799900021"))
    sign_in
    get "/console"

    expect(response.body).to include(submission.public_id, "Signed in as")
    expect(response.body).not_to include(other.public_id)
    get "/console/submissions/#{other.public_id}"
    expect(response).to have_http_status(:not_found)
  end

  it "shows a case with its checks, blockers and decision forms", :aggregate_failures do
    sign_in
    get "/console/submissions/#{submission.public_id}"

    expect(response).to have_http_status(:ok)
    expect(response.body).to include("business_existence", "document_dni", "document_missing", "Your decision", "Approve",
                                     "Request information")
  end

  it "records an approval with the reviewer and reason", :aggregate_failures do
    sign_in
    post "/console/submissions/#{submission.public_id}/reviews", params: { review_action: "approve", reason: "Called the company" }

    expect(response).to redirect_to("/console/submissions/#{submission.public_id}")
    expect(submission.reload.status).to eq("approved")
    expect(Review.sole).to have_attributes(reviewer: "Ana Analyst", reason: "Called the company", channel: "console")
    follow_redirect!
    expect(response.body).to include("Review recorded.", "Ana Analyst")
  end

  it "requests information and refuses a second decision", :aggregate_failures do
    sign_in
    post "/console/submissions/#{submission.public_id}/reviews",
         params: { review_action: "request_information", reason: "Need a readable DNI", checks: %w[document_dni] }
    expect(submission.reload.status).to eq("pending_rfi")

    post "/console/submissions/#{submission.public_id}/reviews", params: { review_action: "approve", reason: "x" }
    follow_redirect!
    expect(response.body).to include("not needs_review")
    expect(Review.count).to eq(1)
  end

  it "ends the session when the key is revoked" do
    sign_in
    issued.first.update!(revoked_at: Time.current)
    get "/console"
    expect(response).to redirect_to("/console/sign_in")
  end

  it "opens a document fact at its page with the span highlighted", :aggregate_failures do
    document = create(:document, :extracted, submission:)
    fact = document_fact(document, { "page" => 1, "start" => 13, "end" => 26 })
    stub_request(:post, "http://localhost:8091/documents/pages")
      .to_return(status: 200, body: { pages: [ { number: 1, text: "DENOMINACION PAMPA SUR SRL QUEDA" } ] }.to_json)
    sign_in
    get "/console/facts/#{fact.id}"

    expect(response).to redirect_to("/console/documents/#{document.public_id}?end=26&fact=#{fact.id}&page=1&start=13")
    follow_redirect!
    expect(response.body).to include("<mark id=\"cited\">PAMPA SUR SRL</mark>", "Open PDF at page 1")
    get "/console/documents/#{document.public_id}/file"
    expect(response.media_type).to eq("application/pdf")
  end

  it "still shows a document when the pipeline cannot be reached" do
    document = create(:document, :extracted, submission:)
    stub_request(:post, "http://localhost:8091/documents/pages").to_raise(Errno::ECONNREFUSED)
    sign_in
    get "/console/documents/#{document.public_id}?page=1&start=0&end=4"
    expect(response.body).to include("not reachable")
  end

  it "shows a connector fact with the snapshot it was parsed from", :aggregate_failures do
    sha = "a" * 64
    SourceSnapshot.create!(sha256: sha, connector: "ar_arca_ci", connector_version: "1", operation: "getPersona_v2",
                           content_type: "application/xml", blob_key: "snapshots/#{sha}", fetched_at: Time.current, recorded_at: Time.current)
    fact = Fact.create!(subject: "ar.cuit:#{submission.tax_id}", field: "entity.status", value: "active", scope: "public",
                        source: "ar_arca_ci", confidence: 1, observed_at: Time.current, recorded_at: Time.current, snapshot_sha256: sha)
    sign_in
    get "/console/facts/#{fact.id}"
    expect(response.body).to include("getPersona_v2", sha)
  end
end
