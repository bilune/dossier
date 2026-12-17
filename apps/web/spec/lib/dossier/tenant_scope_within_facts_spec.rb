require "rails_helper"

RSpec.describe Dossier::TenantScope, ".within" do
  let(:tenant) { create(:tenant) }
  let(:other_tenant) { create(:tenant) }

  def fact(scope, tenant_id = nil)
    Fact.create!(subject: "ar.cuit:30799900013", field: "entity.status", value: scope, scope:, tenant_id:,
                 source: "spec", confidence: 1, observed_at: Time.current, recorded_at: Time.current)
  end

  before do
    fact("public")
    fact("tenant", tenant.id)
    fact("tenant", other_tenant.id)
  end

  it "shows public facts and the scoped tenant's own facts only" do
    visible = described_class.within(tenant.id) { Fact.pluck(:scope, :tenant_id) }

    expect(visible).to contain_exactly([ "public", nil ], [ "tenant", tenant.id ])
  end

  it "keeps fact writes to the owner" do
    expect { described_class.within(tenant.id) { fact("tenant", tenant.id) } }
      .to raise_error(ActiveRecord::StatementInvalid, /permission denied/)
  end
end
