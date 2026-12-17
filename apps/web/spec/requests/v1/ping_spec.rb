require "rails_helper"

RSpec.describe "GET /v1/_ping" do
  let(:tenant) { create(:tenant) }

  it "answers with the caller's tenant for a valid key, inside the tenant scope" do
    _key, token = ApiKey.issue!(tenant:)
    allow(Dossier::TenantScope).to receive(:within).and_call_original

    get "/v1/_ping", headers: { "apiKey" => token }

    expect(response).to have_http_status(:ok)
    expect(response.parsed_body["tenant_id"]).to eq(tenant.id)
    assert_response_schema_confirm(200)
    expect(Dossier::TenantScope).to have_received(:within).with(tenant.id)
  end

  it "rejects a missing key" do
    get "/v1/_ping"

    expect(response).to have_http_status(:unauthorized)
    expect(response.parsed_body.dig("error", "code")).to eq("unauthorized")
    assert_response_schema_confirm(401)
  end

  it "rejects an unknown key" do
    get "/v1/_ping", headers: { "apiKey" => "lgj_unknown" }

    expect(response).to have_http_status(:unauthorized)
    expect(response.parsed_body.dig("error", "code")).to eq("unauthorized")
    assert_response_schema_confirm(401)
  end

  it "rejects a revoked key" do
    key, token = ApiKey.issue!(tenant:)
    key.update!(revoked_at: Time.current)

    get "/v1/_ping", headers: { "apiKey" => token }

    expect(response).to have_http_status(:unauthorized)
    expect(response.parsed_body.dig("error", "code")).to eq("unauthorized")
    assert_response_schema_confirm(401)
  end
end
