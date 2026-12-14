require "rails_helper"

# connector_tasks has no model yet: the worker writes it from Python. These examples pin its
# row-level security policy so the API can be granted access later without leaking across tenants.
RSpec.describe Legajo::TenantScope, ".within" do
  let(:connection) { ActiveRecord::Base.connection }
  let(:tenant) { create(:tenant) }
  let(:other_tenant) { create(:tenant) }

  def insert_task(tenant_id)
    connection.exec_query(<<~SQL, "spec", [ tenant_id, SecureRandom.uuid ])
      INSERT INTO connector_tasks (tenant_id, capability, country, identifiers, idempotency_key,
                                   deadline_at, created_at, updated_at)
      VALUES ($1, 'system.echo', 'ar', '[]', $2, now(), now(), now())
    SQL
  end

  def scoped(&) = Legajo::TenantScope.within(tenant.id, &)

  before do
    insert_task(tenant.id)
    insert_task(other_tenant.id)
  end

  it "denies the API role any access today" do
    expect { scoped { connection.select_value("SELECT count(*) FROM connector_tasks") } }
      .to raise_error(ActiveRecord::StatementInvalid, /permission denied/)
  end

  context "when the API role is granted access" do
    before { connection.execute("GRANT SELECT, INSERT ON connector_tasks TO legajo_api") }

    it "shows only the scoped tenant's tasks" do
      expect(scoped { connection.select_values("SELECT tenant_id FROM connector_tasks") }).to eq([ tenant.id ])
    end

    it "refuses to write a task for another tenant" do
      expect { scoped { insert_task(other_tenant.id) } }
        .to raise_error(ActiveRecord::StatementInvalid, /row-level security/)
    end
  end
end
