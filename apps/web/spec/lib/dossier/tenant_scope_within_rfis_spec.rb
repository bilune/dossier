require "rails_helper"

RSpec.describe Dossier::TenantScope, ".within" do
  let(:tenant) { create(:tenant) }
  let(:other_submission) { create(:submission, policy_id: "pol_ar_default", pack_version: "0.3.0") }

  def scoped(&) = described_class.within(tenant.id, &)

  before do
    Rfi.open!(create(:submission, tenant:, policy_id: "pol_ar_default", pack_version: "0.3.0"), items: [], opened_by: "rule")
    Rfi.open!(other_submission, items: [], opened_by: "rule")
  end

  it "shows only the scoped tenant's RFIs" do
    expect(scoped { Rfi.pluck(:tenant_id) }).to eq([ tenant.id ])
  end

  it "refuses an RFI for another tenant" do
    expect { scoped { Rfi.open!(other_submission, items: [], opened_by: "analyst") } }
      .to raise_error(ActiveRecord::StatementInvalid, /row-level security/)
  end

  it "refuses an RFI pointing at a decision of another submission" do
    own = Submission.where(tenant:).sole
    foreign = Decision.create!(tenant_id: other_submission.tenant_id, submission: other_submission, outcome: "needs_review",
                               rule_pack: "ar/rules@0.3", pack_version: "0.3.0", policy_id: "pol_ar_default", policy_version: 3,
                               auto_approve: false, evaluated_at: Time.current, checks: {}, inputs_sha256: "0" * 64, created_at: Time.current)
    Rfi.where(submission: own).update_all(status: "answered")

    expect { scoped { Rfi.insert!({ tenant_id: tenant.id, submission_id: own.id, decision_id: foreign.id, opened_by: "rule", items: [], expires_at: 1.day.from_now }) } }
      .to raise_error(ActiveRecord::InvalidForeignKey)
  end

  it "cannot delete RFIs" do
    expect { scoped { ActiveRecord::Base.connection.execute("DELETE FROM rfis") } }
      .to raise_error(ActiveRecord::StatementInvalid, /permission denied/)
  end
end
