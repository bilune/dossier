require "rails_helper"

RSpec.describe Dossier::TenantScope, ".within" do
  let(:tenant) { create(:tenant) }
  let(:submission) { create(:submission, tenant:) }
  let(:other_submission) { create(:submission) }

  def record(submission)
    Decision.create!(tenant_id: submission.tenant_id, submission:, outcome: "needs_review", rule_pack: "ar/rules@0.3",
                     pack_version: "0.3.0", policy_id: "pol_ar_default", policy_version: 3, auto_approve: false,
                     evaluated_at: Time.current, checks: {}, inputs_sha256: Decision.inputs_sha256({}), created_at: Time.current)
  end

  def scoped(&) = described_class.within(tenant.id, &)

  before do
    record(submission)
    record(other_submission)
  end

  it "shows only the scoped tenant's decisions" do
    expect(scoped { Decision.pluck(:tenant_id) }).to eq([ tenant.id ])
  end

  it "refuses a decision for another tenant or for another tenant's submission" do
    expect { scoped { record(other_submission) } }.to raise_error(ActiveRecord::StatementInvalid, /row-level security/)
    expect { scoped { Decision.insert!(record(submission).attributes.except("id").merge("submission_id" => other_submission.id)) } }
      .to raise_error(ActiveRecord::InvalidForeignKey)
  end

  it "keeps decisions append-only" do
    %w[UPDATE\ decisions\ SET\ outcome\ =\ 'approved' DELETE\ FROM\ decisions].each do |sql|
      expect { scoped { ActiveRecord::Base.connection.execute(sql) } }.to raise_error(ActiveRecord::StatementInvalid, /permission denied/)
    end
  end
end
