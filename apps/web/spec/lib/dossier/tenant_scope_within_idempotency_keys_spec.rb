require "rails_helper"

RSpec.describe Dossier::TenantScope, ".within" do
  let(:tenant) { create(:tenant) }
  let(:other_tenant) { create(:tenant) }

  def store(tenant) = IdempotencyKey.create!(tenant:, key: "shared", request_digest: "d", response_body: "{}")

  def scoped(&) = described_class.within(tenant.id, &)

  before do
    store(tenant)
    store(other_tenant)
  end

  it "shows only the scoped tenant's stored responses" do
    expect(scoped { IdempotencyKey.pluck(:tenant_id) }).to eq([ tenant.id ])
  end

  it "refuses to write a stored response for another tenant" do
    expect { scoped { IdempotencyKey.create!(tenant: other_tenant, key: "other", request_digest: "d") } }
      .to raise_error(ActiveRecord::StatementInvalid, /row-level security/)
  end

  it "cannot change another tenant's stored response" do
    expect(scoped { IdempotencyKey.where(tenant: other_tenant).update_all(response_body: "x") }).to eq(0)
  end
end
