require "rails_helper"

RSpec.describe Dossier::TenantScope, ".within" do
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

  def scoped(&) = described_class.within(tenant.id, &)

  before do
    insert_task(tenant.id)
    insert_task(other_tenant.id)
  end

  it "shows only the scoped tenant's tasks" do
    expect(scoped { connection.select_values("SELECT tenant_id FROM connector_tasks") }).to eq([ tenant.id ])
  end

  it "refuses to write a task for another tenant" do
    expect { scoped { insert_task(other_tenant.id) } }
      .to raise_error(ActiveRecord::StatementInvalid, /row-level security/)
  end

  it "refuses to insert a task that is already completed" do
    expect do
      scoped do
        connection.exec_query(<<~SQL, "spec", [ tenant.id, SecureRandom.uuid ])
          INSERT INTO connector_tasks (tenant_id, capability, country, identifiers, idempotency_key, deadline_at,
                                       status, outcome, result, completed_at, created_at, updated_at)
          VALUES ($1, 'system.echo', 'ar', '[]', $2, now(), 'done', 'ok', '{}', now(), now(), now())
        SQL
      end
    end.to raise_error(ActiveRecord::StatementInvalid, /row-level security/)
  end

  it "keeps task completion to the owner" do
    expect { scoped { connection.execute("UPDATE connector_tasks SET status = 'done'") } }
      .to raise_error(ActiveRecord::StatementInvalid, /permission denied/)
  end
end
