require "rails_helper"

RSpec.describe "Webhook endpoints and event replay" do
  let(:tenant) { create(:tenant) }
  let(:headers) { api_headers(tenant) }

  describe "POST /v1/webhook_endpoints" do
    it "registers an endpoint and returns its secret once" do
      post "/v1/webhook_endpoints", params: { url: "https://hooks.example.test/dossier" }.to_json, headers: headers

      expect(response).to have_http_status(:created)
      assert_response_schema_confirm(201)
      expect(response.parsed_body["secret"]).to eq(WebhookEndpoint.sole.signing_secret)
    end

    it "accepts loopback and .test hosts in any spelling" do
      [ "http://LOCALHOST:8080/x", "https://hooks.EXAMPLE.TEST/x", "http://127.0.0.2/x", "http://[0:0:0:0:0:0:0:1]:9/x" ].each do |url|
        post "/v1/webhook_endpoints", params: { url: }.to_json, headers: headers

        expect(response).to have_http_status(:created), url
      end
    end

    it "rejects URLs that are not http or https, not parseable or not local" do
      [ "ftp://hooks.example.test", "mailto:test", "http://localhost:0/x", "https://hooks.example.com/x" ].each do |url|
        post "/v1/webhook_endpoints", params: { url: }.to_json, headers: headers

        expect(response).to have_http_status(:unprocessable_content), url
        assert_response_schema_confirm(422)
        expect(response.parsed_body.dig("error", "fields", 0)).to include("field" => "url", "code" => "invalid_url")
      end
    end

    it "returns the original endpoint for a repeated Idempotency-Key" do
      body = { url: "https://hooks.example.test/dossier" }.to_json
      post "/v1/webhook_endpoints", params: body, headers: headers.merge("Idempotency-Key" => "key-1")
      original = response.body
      post "/v1/webhook_endpoints", params: body, headers: headers.merge("Idempotency-Key" => "key-1")

      expect(response).to have_http_status(:created)
      assert_response_schema_confirm(201)
      expect(response.body).to eq(original)
      expect(response.parsed_body["secret"]).to eq(WebhookEndpoint.sole.signing_secret)
    end

    it "keeps the URL out of the logs" do
      log = StringIO.new
      original, Rails.logger, ActiveRecord::Base.logger = Rails.logger, ActiveSupport::Logger.new(log), ActiveSupport::Logger.new(log)
      post "/v1/webhook_endpoints", params: { url: "https://hooks.example.test/secret-path" }.to_json, headers: headers
      Rails.logger = ActiveRecord::Base.logger = original

      expect(log.string).to include("webhook_endpoints")
      expect(log.string).not_to include("secret-path")
    end
  end

  describe "POST /v1/events/{id}/replay" do
    let!(:endpoint) { create(:webhook_endpoint, tenant:) }
    let!(:event) { OutboxEvent.find_by!(subject_id: create(:submission, tenant:).id) }
    let(:bodies) { [] }

    before do
      stub_request(:post, endpoint.url).to_return do |request|
        bodies << [ request.headers["Dossier-Event-Id"], request.body ]
        { status: 200 }
      end
    end

    it "sends the same event ID and body again after the original delivery" do
      WebhookDispatchJob.perform_now
      expect(bodies.size).to eq(1)

      post "/v1/events/#{event.public_id}/replay", headers: headers
      expect(response).to have_http_status(:accepted)
      assert_response_schema_confirm(202)
      WebhookDispatchJob.perform_now

      expect(bodies).to eq([ [ event.public_id, bodies.first.last ] ] * 2)
    end

    it "replays the stored answer for a repeated key and refuses the key on another event" do
      2.times { post "/v1/events/#{event.public_id}/replay", headers: headers.merge("Idempotency-Key" => "key-1") }
      expect(response).to have_http_status(:accepted)
      expect(WebhookDelivery.count).to eq(1)

      other = OutboxEvent.find_by!(subject_id: create(:submission, tenant:).id)
      post "/v1/events/#{other.public_id}/replay", headers: headers.merge("Idempotency-Key" => "key-1")
      expect(response).to have_http_status(:unprocessable_content)
      assert_response_schema_confirm(422)
    end

    it "answers 404 for another tenant's event" do
      other_event = OutboxEvent.find_by!(subject_id: create(:submission).id)

      post "/v1/events/#{other_event.public_id}/replay", headers: headers

      expect(response).to have_http_status(:not_found)
      assert_response_schema_confirm(404)
    end
  end
end
