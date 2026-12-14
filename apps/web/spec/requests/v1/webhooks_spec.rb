require "rails_helper"

RSpec.describe "Webhook endpoints and event replay" do
  let(:tenant) { create(:tenant) }
  let(:headers) { api_headers(tenant) }

  describe "POST /v1/webhook_endpoints" do
    it "registers an endpoint and returns its secret once" do
      post "/v1/webhook_endpoints", params: { url: "https://hooks.example.test/legajo" }.to_json, headers: headers

      expect(response).to have_http_status(:created)
      assert_response_schema_confirm(201)
      expect(response.parsed_body["secret"]).to eq(WebhookEndpoint.sole.signing_secret)
    end

    it "rejects a URL that is not http or https" do
      post "/v1/webhook_endpoints", params: { url: "ftp://hooks.example.test" }.to_json, headers: headers

      expect(response).to have_http_status(:unprocessable_content)
      assert_response_schema_confirm(422)
      expect(response.parsed_body.dig("error", "fields", 0)).to include("field" => "url", "code" => "invalid_url")
    end
  end

  describe "POST /v1/events/{id}/replay" do
    let!(:endpoint) { create(:webhook_endpoint, tenant:) }
    let(:event) { OutboxEvent.find_by!(subject_id: create(:submission, tenant:).id) }

    before { stub_request(:post, endpoint.url).to_return(status: 200) }

    it "sends the same event ID and body again" do
      WebhookDispatchJob.perform_now
      post "/v1/events/#{event.public_id}/replay", headers: headers

      expect(response).to have_http_status(:accepted)
      assert_response_schema_confirm(202)
      WebhookDispatchJob.perform_now
      bodies = WebMock::RequestRegistry.instance.requested_signatures.hash.keys.map(&:body)
      expect(a_request(:post, endpoint.url).with(headers: { "Legajo-Event-Id" => event.public_id })).to have_been_made.twice
      expect(bodies.uniq.size).to eq(1)
    end

    it "answers 404 for another tenant's event" do
      other_event = OutboxEvent.find_by!(subject_id: create(:submission).id)

      post "/v1/events/#{other_event.public_id}/replay", headers: headers

      expect(response).to have_http_status(:not_found)
      assert_response_schema_confirm(404)
    end
  end
end
