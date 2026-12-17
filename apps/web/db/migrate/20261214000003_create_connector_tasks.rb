# Work handed from the control plane to the Python connector workers (ADR 0015). Workers connect as the
# owner and claim across tenants; the policy confines dossier_api like every tenant-owned table.
class CreateConnectorTasks < ActiveRecord::Migration[8.1]
  def change
    create_table :connector_tasks, id: :uuid do |t|
      t.references :tenant, type: :uuid, null: false, foreign_key: true
      t.string :capability, null: false
      t.string :country, null: false
      t.jsonb :identifiers, null: false
      t.string :idempotency_key, null: false, index: { unique: true }
      t.datetime :deadline_at, null: false
      t.jsonb :trace_context, null: false, default: {}
      t.string :status, null: false, default: "pending"
      t.integer :attempts, null: false, default: 0
      t.datetime :claimed_at
      t.datetime :completed_at
      t.string :connector
      t.string :outcome
      t.jsonb :result
      t.timestamps
    end
    add_index :connector_tasks, :created_at, where: "status = 'pending'", name: "index_connector_tasks_pending"
    add_check_constraint :connector_tasks, "status IN ('pending', 'running', 'done')", name: "connector_tasks_status"

    reversible do |direction|
      direction.up do
        execute <<~SQL
          ALTER TABLE connector_tasks ENABLE ROW LEVEL SECURITY;
          CREATE POLICY tenant_isolation ON connector_tasks TO dossier_api
            USING (tenant_id::text = current_setting('app.tenant_id', true))
            WITH CHECK (tenant_id::text = current_setting('app.tenant_id', true));
        SQL
      end
      direction.down do
        execute <<~SQL
          DROP POLICY tenant_isolation ON connector_tasks;
        SQL
      end
    end
  end
end
