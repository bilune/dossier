require "rails_helper"

RSpec.describe Legajo::TenantScope, ".within" do
  let(:tenant) { create(:tenant) }
  let(:other_submission) { create(:submission, policy_id: "pol_ar_default", pack_version: "0.1.0") }

  def scoped(&) = described_class.within(tenant.id, &)

  before do
    Rfi.open!(create(:submission, tenant:, policy_id: "pol_ar_default", pack_version: "0.1.0"), items: [], opened_by: "rule")
    Rfi.open!(other_submission, items: [], opened_by: "rule")
  end

  it "shows only the scoped tenant's RFIs" do
    expect(scoped { Rfi.pluck(:tenant_id) }).to eq([ tenant.id ])
  end

  it "refuses an RFI for another tenant" do
    expect { scoped { Rfi.open!(other_submission, items: [], opened_by: "analyst") } }
      .to raise_error(ActiveRecord::StatementInvalid, /row-level security/)
  end

  it "cannot delete RFIs" do
    expect { scoped { ActiveRecord::Base.connection.execute("DELETE FROM rfis") } }
      .to raise_error(ActiveRecord::StatementInvalid, /permission denied/)
  end
end
