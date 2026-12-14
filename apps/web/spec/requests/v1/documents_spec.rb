require "rails_helper"

RSpec.describe "POST /v1/submissions/{id}/documents" do
  let(:tenant) { create(:tenant) }
  let(:submission) { create(:submission, tenant:) }
  let(:pdf) { "%PDF-1.7 synthetic estatuto" }

  def upload(body = pdf, document_type: "estatuto", content_type: "application/pdf", target: submission, extra: {})
    post "/v1/submissions/#{target.public_id}/documents?document_type=#{document_type}",
         params: body, headers: api_headers(tenant, "Content-Type" => content_type).merge(extra)
  end

  it "stores the PDF pending extraction" do
    upload

    expect(response).to have_http_status(:created)
    assert_response_schema_confirm(201)
    expect(response.parsed_body).to include("document_type" => "estatuto", "status" => "pending",
                                            "sha256" => Digest::SHA256.hexdigest(pdf), "byte_size" => pdf.bytesize)
    expect(Document.sole).to have_attributes(submission:, tenant_id: tenant.id, content: pdf)
  end

  it "refuses another media type" do
    upload(content_type: "image/png")

    expect(response).to have_http_status(:unsupported_media_type)
    assert_response_schema_confirm(415)
    expect(Document.count).to eq(0)
  end

  it "refuses an unknown document type and an empty body" do
    upload(document_type: "factura")
    expect(response.parsed_body.dig("error", "fields", 0, "field")).to eq("document_type")
    assert_response_schema_confirm(422)

    upload("")
    expect(response.parsed_body.dig("error", "fields", 0)).to include("field" => "body", "code" => "required")
    expect(Document.count).to eq(0)
  end

  it "refuses a body over the size limit" do
    stub_const("Document::MAX_BYTES", 8)
    upload

    expect(response).to have_http_status(:unprocessable_content)
    expect(response.parsed_body.dig("error", "fields", 0, "code")).to eq("too_large")
  end

  it "refuses uploads once the submission runs" do
    SubmissionRun.start!(submission)
    upload

    expect(response).to have_http_status(:conflict)
    assert_response_schema_confirm(409)
  end

  it "answers 404 for another tenant's submission" do
    upload(target: create(:submission))

    expect(response).to have_http_status(:not_found)
    assert_response_schema_confirm(404)
  end

  it "replays a repeated Idempotency-Key" do
    2.times { upload(extra: { "Idempotency-Key" => "doc-1" }) }

    expect(response).to have_http_status(:created)
    expect(Document.count).to eq(1)
  end

  it "answers 422 for a binary body declared with a non-ASCII type under an Idempotency-Key" do
    upload("%PDF-\xFF\xFE".b, document_type: CGI.escape("pódér"), extra: { "Idempotency-Key" => "doc-1" })

    expect(response).to have_http_status(:unprocessable_content)
  end

  it "refuses an Idempotency-Key reused for the same bytes as another type" do
    upload(extra: { "Idempotency-Key" => "doc-1" })
    upload(document_type: "poder", extra: { "Idempotency-Key" => "doc-1" })

    expect(response.parsed_body.dig("error", "code")).to eq("idempotency_key_reused")
    expect(Document.count).to eq(1)
  end
end
