require "rails_helper"

RSpec.describe "Review console" do
  let(:tenant) { create(:tenant) }
  let(:submission) { review_case(create(:submission, tenant:)) }
  let(:issued) { ApiKey.issue!(tenant:) }

  def sign_in(token = issued.last, reviewer: "Ana Analyst")
    post "/console/sign_in", params: { api_key: token, reviewer: }
  end

  def review(**params)
    post "/console/submissions/#{submission.public_id}/reviews", params: { case_version: Review.case_version(submission), **params }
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
    review(review_action: "approve", reason: "Called the company")

    expect(response).to redirect_to("/console/submissions/#{submission.public_id}")
    expect(submission.reload.status).to eq("approved")
    expect(Review.sole).to have_attributes(reviewer: "Ana Analyst", reason: "Called the company", channel: "console")
    follow_redirect!
    expect(response.body).to include("Review recorded.", "Ana Analyst")
  end

  it "requests information and refuses a second decision", :aggregate_failures do
    sign_in
    review(review_action: "request_information", reason: "Need a readable DNI", checks: %w[document_dni])
    expect(submission.reload.status).to eq("pending_rfi")

    review(review_action: "approve", reason: "x")
    follow_redirect!
    expect(response.body).to include("not needs_review")
    expect(Review.count).to eq(1)
  end

  it "opens the verification report of a decided case" do
    sign_in
    get "/console/submissions/#{submission.public_id}/report"
    expect(response.body).to include("Informe de verificación de persona jurídica")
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
      .to_return(status: 200, body: '{"pages": [{"number": 1.0, "text": "DENOMINACION PAMPA SUR SRL QUEDA"}]}')
    sign_in
    get "/console/facts/#{fact.id}"

    expect(response).to redirect_to("/console/documents/#{document.public_id}?fact=#{fact.id}#cited")
    follow_redirect!
    expect(response.body).to include("<mark id=\"cited\">PAMPA SUR SRL</mark>", "Open PDF at page 1")
    get "/console/documents/#{document.public_id}?fact=#{fact.id}&page=1&start=0&end=12"
    expect(response.body).to include("<mark id=\"cited\">PAMPA SUR SRL</mark>")
  end

  it "serves the PDF itself" do
    document = create(:document, :extracted, submission:)
    sign_in
    get "/console/documents/#{document.public_id}/file"
    expect(response.media_type).to eq("application/pdf")
  end

  it "still shows a document when the pipeline cannot be reached or answers out of contract", :aggregate_failures do
    document = create(:document, :extracted, submission:)
    stub_request(:post, "http://localhost:8091/documents/pages").to_raise(Errno::ECONNREFUSED).then
                                                                .to_return(status: 200, body: { pages: [ nil ] }.to_json)
    sign_in
    2.times do
      get "/console/documents/#{document.public_id}?page=1&start=0&end=4"
      expect(response.body).to include("not reachable")
    end
  end

  it "asks the pipeline for page text only once a page is chosen" do
    document = create(:document, :extracted, submission:)
    sign_in
    get "/console/documents/#{document.public_id}"
    expect(response.body).to include("Pick a field")
  end

  it "cites documents of the tenant's other cases that a derived check relied on" do
    other = create(:submission, tenant:, tax_id: "30799900072")
    register = create(:document, :extracted, submission: other, document_type: "registro_acciones")
    submission.check_runs.find_by!(check_code: "document_dni").update!(evidence_refs: [ { "document_id" => register.public_id } ])
    sign_in
    get "/console/submissions/#{submission.public_id}"
    expect(response.body).to include("/console/documents/#{register.public_id}")
  end

  it "refuses a decision on a case that changed since it was opened, or without its version", :aggregate_failures do
    sign_in
    stale = Review.case_version(submission)
    Review.record!(submission, action: "request_information", reason: "DNI", reviewer: "Bea", channel: "console", checks: %w[document_dni])
    travel 1.second
    SubmissionRun.expire_rfi!(submission, submission.rfis.sole)
    [ stale, "" ].each do |case_version|
      post "/console/submissions/#{submission.public_id}/reviews", params: { review_action: "approve", reason: "x", case_version: }
      follow_redirect!
      expect(response.body).to include("changed since you opened it")
    end
    expect(submission.reload.status).to eq("needs_review")
  end

  it "pages through long lists of cases", :aggregate_failures do
    stub_const("Console::SubmissionsController::PAGE_SIZE", 1)
    first = submission
    second = review_case(create(:submission, tenant:, tax_id: "30799900021"))
    sign_in
    get "/console?status=needs_review&page=2"
    expect(response.body).to include(first.public_id, "Page 2 of 2", "Newer")
    expect(response.body).not_to include(second.public_id)
    get "/console?status=needs_review&page=9"
    expect(response.body).to include("Page 2 of 2")
    get "/console?status=needs_review&page[]=2"
    expect(response.body).to include("Page 1 of 2")
  end

  it "refuses a reviewer name with a null byte" do
    sign_in(reviewer: "An\u0000a")
    expect(response).to have_http_status(:unprocessable_content)
  end

  it "shows a connector fact with the snapshot it was parsed from", :aggregate_failures do
    sha = "a" * 64
    SourceSnapshot.create!(sha256: sha, connector: "ar_arca_ci", connector_version: "1", operation: "getPersona_v2",
                           content_type: "application/xml", blob_key: "snapshots/#{sha}", fetched_at: Time.current, recorded_at: Time.current)
    fact = Fact.create!(subject: "ar.cuit:#{submission.tax_id}", field: "entity.status", value: "active", scope: "public",
                        source: "ar_arca_ci", confidence: 1, observed_at: Time.current, recorded_at: Time.current, snapshot_sha256: sha)
    sign_in
    get "/console/facts/#{fact.id}"
    expect(response.body).to include("getPersona_v2", sha, "snapshots/#{sha}")
    SourceSnapshot.where(sha256: sha).update_all(blob_key: "unstored/#{sha}")
    get "/console/facts/#{fact.id}"
    expect(response.body).to include("only its record remains")
  end
end
