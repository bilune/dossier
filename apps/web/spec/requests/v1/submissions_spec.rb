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

    it "stores the declared beneficial owners" do
      owners = [ { "name" => "JUAN CARLOS PEREYRA", "dni" => "90000001" }, { "name" => "MARIA LAURA GOMEZ", "dni" => "90000002" } ]
      create_submission(country_code: "ar", tax_id: "30799900013", declared_beneficial_owners: owners)
      get "/v1/submissions/#{response.parsed_body['id']}", headers: headers

      assert_response_schema_confirm(200)
      expect(response.parsed_body["declared_beneficial_owners"]).to eq(owners)
    end

    it "rejects a declared owner without a valid DNI or with a null byte in the name" do
      owners = [ { "name" => "X", "dni" => "12" }, { "name" => "X", "dni" => "90000001\n123" }, { "name" => "X", "dni" => "9000000\n" },
                 { "name" => "X", "dni" => "\n9000000" }, { "name" => "X\u0000", "dni" => "90000001" } ]
      owners.each do |owner|
        create_submission(country_code: "ar", tax_id: "30799900013", declared_beneficial_owners: [ owner ])

        expect(response).to have_http_status(:unprocessable_content)
        expect(response.parsed_body.dig("error", "fields", 0, "field")).to eq("declared_beneficial_owners")
      end
      expect(response.parsed_body.dig("error", "fields", 0, "message")).to include("without null bytes")
    end

    it "keeps a requested policy and refuses one the pack does not have", :aggregate_failures do
      tenant.update!(auto_approve_enabled: true)
      create_submission(country_code: "ar", tax_id: "30799900013", policy_id: "pol_ar_auto_approve")

      assert_response_schema_confirm(201)
      expect(response.parsed_body["policy_id"]).to eq("pol_ar_auto_approve")
      [ "pol_ar_missing", "../pol_ar_default" ].each do |policy_id|
        create_submission(country_code: "ar", tax_id: "30799900013", policy_id:)

        expect(response).to have_http_status(:unprocessable_content)
        expect(response.parsed_body.dig("error", "fields", 0)).to include("field" => "policy_id")
      end
    end

    it "refuses an auto-approve policy for a tenant not enabled for it" do
      create_submission(country_code: "ar", tax_id: "30799900013", policy_id: "pol_ar_auto_approve")

      expect(response).to have_http_status(:unprocessable_content)
      expect(response.parsed_body.dig("error", "fields", 0)).to include("field" => "policy_id", "code" => "auto_approve_not_enabled")
    end

    it "accepts an owner name with a literal backslash sequence" do
      create_submission(country_code: "ar", tax_id: "30799900013", declared_beneficial_owners: [ { "name" => "X \\u0000", "dni" => "9000000" } ])

      expect(response).to have_http_status(:created)
    end

    it "stores the applicant and the customer's evidence" do
      evidence = { "applicant" => { "dni" => "90000007", "name" => "PABLO MARTIN ROLDAN" },
                   "identity_verification" => { "result" => "match", "dni" => "90000007", "vendor" => "idv-sim", "reference" => "r-1",
                                                "verified_at" => "2026-12-01T10:00:00Z" },
                   "bank_account" => { "titular_cuit" => "30799900013", "result" => "match", "reference" => nil } }
      create_submission(country_code: "ar", tax_id: "30799900013", **evidence)
      get "/v1/submissions/#{response.parsed_body['id']}", headers: headers

      assert_response_schema_confirm(200)
      expect(response.parsed_body).to include(evidence)
    end

    it "rejects evidence whose identifiers are not whole digits" do
      [ { applicant: { "dni" => "9000000\n", "name" => "X" } }, { identity_verification: { "result" => "match", "dni" => "\n9000000" } },
        { bank_account: { "titular_cuit" => "3079990001\n", "result" => "match" } }, { applicant: { "dni" => "90000007", "name" => "X\u0000" } } ]
        .each do |evidence|
          create_submission(country_code: "ar", tax_id: "30799900013", **evidence)

          expect(response).to have_http_status(:unprocessable_content)
          expect(response.parsed_body.dig("error", "fields", 0, "field")).to eq(evidence.keys.first.to_s)
        end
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

    it "rejects values of the wrong JSON type before coercion" do
      create_submission(country_code: "ar", tax_id: 30_799_900_013, external_id: true)

      expect(response).to have_http_status(:unprocessable_content)
      assert_response_schema_confirm(422)
      codes = response.parsed_body.dig("error", "fields").to_h { |f| [ f["field"], f["code"] ] }
      expect(codes).to eq("tax_id" => "invalid_type", "external_id" => "invalid_type")
    end

    it "rejects an external_id with a null byte" do
      create_submission(country_code: "ar", tax_id: "30799900013", external_id: "a\u0000b")

      expect(response).to have_http_status(:unprocessable_content)
      expect(response.parsed_body.dig("error", "fields", 0, "field")).to eq("external_id")
    end

    it "reads attributes only from the JSON body" do
      post "/v1/submissions?tax_id=20281234561", params: { country_code: "ar", tax_id: "30799900013" }.to_json,
                                                 headers: headers

      expect(response.parsed_body["tax_id"]).to eq("30799900013")
    end

    it "reports contract and domain errors together" do
      create_submission(country_code: "zz", tax_id: 30_799_900_013)

      codes = response.parsed_body.dig("error", "fields").to_h { |f| [ f["field"], f["code"] ] }
      expect(codes).to eq("country_code" => "unsupported_country", "tax_id" => "invalid_type")
    end

    it "refuses bodies that are not sent as JSON" do
      body = { country_code: "ar", tax_id: "30799900013" }.to_json
      expect { post "/v1/submissions", params: body, headers: headers.merge("Content-Type" => "text/plain") }
        .not_to change(Submission, :count)

      expect(response).to have_http_status(:unsupported_media_type)
      assert_response_schema_confirm(415)
    end

    it "replays a retry that differs only in its query string" do
      body = { country_code: "ar", tax_id: "30799900013" }.to_json
      post "/v1/submissions?attempt=1", params: body, headers: headers.merge("Idempotency-Key" => "key-1")
      post "/v1/submissions?attempt=2", params: body, headers: headers.merge("Idempotency-Key" => "key-1")

      expect(response).to have_http_status(:created)
      expect(Submission.count).to eq(1)
    end

    it "rejects a blank Idempotency-Key without writing" do
      expect { create_submission({ country_code: "ar", tax_id: "30799900013" }, "Idempotency-Key" => " ") }
        .not_to change(Submission, :count)

      expect(response).to have_http_status(:unprocessable_content)
      assert_response_schema_confirm(422)
    end

    it "keeps the stored response, which carries the CUIT, out of the SQL log" do
      log = StringIO.new
      original, ActiveRecord::Base.logger = ActiveRecord::Base.logger, ActiveSupport::Logger.new(log)
      create_submission({ country_code: "ar", tax_id: "30799900013" }, "Idempotency-Key" => "key-1")
      ActiveRecord::Base.logger = original

      expect(log.string).to include("idempotency_keys")
      expect(log.string).not_to include("30799900013")
    end

    it "requires an API key and writes nothing without one" do
      post "/v1/submissions", params: { country_code: "ar", tax_id: "30799900013" }.to_json,
                              headers: { "Content-Type" => "application/json", "Idempotency-Key" => "key-1" }

      expect(response).to have_http_status(:unauthorized)
      assert_response_schema_confirm(401)
      expect([ Submission.count, IdempotencyKey.count ]).to eq([ 0, 0 ])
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

    it "answers 404 for an uppercase variant of an existing ID" do
      submission = create(:submission, tenant:, id: "0f8fad5b-d9cb-469f-a165-70867728950e")

      get "/v1/submissions/sub_#{submission.public_id.delete_prefix('sub_').upcase}", headers: headers

      expect(response).to have_http_status(:not_found)
    end

    it "requires an API key" do
      get "/v1/submissions/#{create(:submission).public_id}"

      expect(response).to have_http_status(:unauthorized)
      assert_response_schema_confirm(401)
    end
  end
end
