require "rails_helper"

RSpec.describe Legajo::TenantScope, ".within" do
  let(:tenant) { create(:tenant) }

  before do
    create(:document, submission: create(:submission, tenant:))
    create(:document)
  end

  def scoped(&) = described_class.within(tenant.id, &)

  it "shows only the scoped tenant's documents" do
    expect(scoped { Document.pluck(:tenant_id) }).to eq([ tenant.id ])
  end

  it "keeps extraction results to the owner" do
    expect { scoped { ActiveRecord::Base.connection.execute("UPDATE documents SET status = 'extracted'") } }
      .to raise_error(ActiveRecord::StatementInvalid, /permission denied/)
  end
end
