require "rails_helper"

RSpec.describe Dossier::TenantScope do
  let(:tenant) { create(:tenant) }
  let(:other_tenant) { create(:tenant) }

  before do
    Submission.create!(tenant:, country_code: "ar", tax_id: "30799900013")
    Submission.create!(tenant: other_tenant, country_code: "ar", tax_id: "30799900013")
  end

  it "shows only the scoped tenant's rows" do
    tenant_ids = described_class.within(tenant.id) { Submission.pluck(:tenant_id) }

    expect(tenant_ids).to eq([ tenant.id ])
  end

  it "refuses to write a row for another tenant" do
    expect do
      described_class.within(tenant.id) { Submission.create!(tenant: other_tenant, country_code: "ar", tax_id: "30799900013") }
    end.to raise_error(ActiveRecord::StatementInvalid, /row-level security/)
  end

  it "restores the owner's view afterwards" do
    described_class.within(tenant.id) { Submission.count }

    expect(Submission.count).to eq(2)
  end

  it "refuses to nest, which would drop the enclosing scope" do
    expect do
      described_class.within(tenant.id) { described_class.within(tenant.id) { nil } }
    end.to raise_error(described_class::NestedScopeError)
  end

  it "keeps tenants out of reach of the API role" do
    expect { described_class.within(tenant.id) { Tenant.count } }
      .to raise_error(ActiveRecord::StatementInvalid, /permission denied/)
  end

  it "keeps API keys out of reach of the API role" do
    expect { described_class.within(tenant.id) { ApiKey.count } }
      .to raise_error(ActiveRecord::StatementInvalid, /permission denied/)
  end
end
