require "rails_helper"

RSpec.describe "GET /v1/_ping" do
  let(:tenant) { create(:tenant) }

  it "answers with the caller's tenant for a valid key" do
    _key, token = ApiKey.issue!(tenant:)

    get "/v1/_ping", headers: { "apiKey" => token }

    expect(response).to have_http_status(:ok)
    expect(response.parsed_body["tenant_id"]).to eq(tenant.id)
    assert_response_schema_confirm(200)
  end

  it "rejects a missing key" do
    get "/v1/_ping"

    expect(response).to have_http_status(:unauthorized)
    assert_response_schema_confirm(401)
  end

  it "rejects a revoked key" do
    key, token = ApiKey.issue!(tenant:)
    key.update!(revoked_at: Time.current)

    get "/v1/_ping", headers: { "apiKey" => token }

    expect(response).to have_http_status(:unauthorized)
  end
end
