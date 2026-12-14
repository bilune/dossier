require "rails_helper"

RSpec.describe "/v1/submissions" do
  let(:tenant) { create(:tenant) }
  let(:headers) { api_headers(tenant) }

  def create_submission(body, extra_headers = {})
    post "/v1/submissions", params: body.to_json, headers: headers.merge(extra_headers)
  end

  describe "POST" do
    it "creates a pending submission from a valid CUIT" do
      create_submission(country_code: "ar", tax_id: "30-79990001-3", external_id: "client-42")

      expect(response).to have_http_status(:created)
      assert_response_schema_confirm(201)
      body = response.parsed_body
      expect(body).to include("status" => "pending", "tax_id" => "30799900013", "external_id" => "client-42")
      expect(Submission.find_by_public_id!(body["id"]).tenant).to eq(tenant)
    end

    it "rejects a bad check digit with a field error" do
      expect { create_submission(country_code: "ar", tax_id: "30799900014") }.not_to change(Submission, :count)

      expect(response).to have_http_status(:unprocessable_content)
      assert_response_schema_confirm(422)
      expect(response.parsed_body["error"]).to include(
        "code" => "invalid_request",
        "fields" => [ include("field" => "tax_id", "code" => "invalid_check_digit") ]
      )
    end

    it "reports missing, malformed and unsupported fields" do
      create_submission(country_code: "zz", tax_id: "3079990001")

      expect(response).to have_http_status(:unprocessable_content)
      assert_response_schema_confirm(422)
      codes = response.parsed_body.dig("error", "fields").to_h { |f| [ f["field"], f["code"] ] }
      expect(codes).to eq("country_code" => "unsupported_country", "tax_id" => "invalid_format")

      create_submission({})
      codes = response.parsed_body.dig("error", "fields").to_h { |f| [ f["field"], f["code"] ] }
      expect(codes).to eq("country_code" => "required", "tax_id" => "required")
    end

    it "replays the original response for a repeated Idempotency-Key" do
      body = { country_code: "ar", tax_id: "30799900013" }
      create_submission(body, "Idempotency-Key" => "key-1")
      original = response.body

      expect { create_submission(body, "Idempotency-Key" => "key-1") }.not_to change(Submission, :count)
      expect(response).to have_http_status(:created)
      expect(response.body).to eq(original)
      assert_response_schema_confirm(201)
    end

    it "rejects a key reused for a different request" do
      create_submission({ country_code: "ar", tax_id: "30799900013" }, "Idempotency-Key" => "key-1")
      create_submission({ country_code: "ar", tax_id: "30712345671" }, "Idempotency-Key" => "key-1")

      expect(response).to have_http_status(:unprocessable_content)
      expect(response.parsed_body.dig("error", "code")).to eq("idempotency_key_reused")
      assert_response_schema_confirm(422)
    end

    it "keeps keys apart per tenant" do
      body = { country_code: "ar", tax_id: "30799900013" }
      create_submission(body, "Idempotency-Key" => "shared")
      post "/v1/submissions", params: body.to_json, headers: api_headers(create(:tenant), "Idempotency-Key" => "shared")

      expect(response).to have_http_status(:created)
      expect(Submission.count).to eq(2)
    end

    it "forgets the key when the request fails before committing" do
      allow(SubmissionSerializer).to receive(:call).and_raise("boom")
      body = { country_code: "ar", tax_id: "30799900013" }
      expect { create_submission(body, "Idempotency-Key" => "key-1") }.to raise_error("boom")
      expect(IdempotencyKey.count).to eq(0)
      expect(Submission.count).to eq(0)
    end
  end

  describe "GET /v1/submissions/{id}" do
    it "returns the caller's submission" do
      submission = create(:submission, tenant:)

      get "/v1/submissions/#{submission.public_id}", headers: headers

      expect(response).to have_http_status(:ok)
      assert_response_schema_confirm(200)
      expect(response.parsed_body).to include("id" => submission.public_id, "status" => "pending")
    end

    it "answers 404 for another tenant's submission and for malformed IDs" do
      other = create(:submission)

      get "/v1/submissions/#{other.public_id}", headers: headers
      expect(response).to have_http_status(:not_found)
      assert_response_schema_confirm(404)

      get "/v1/submissions/sub_nothex", headers: headers
      expect(response).to have_http_status(:not_found)
    end
  end
end
