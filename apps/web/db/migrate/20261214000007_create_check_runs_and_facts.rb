# A run plans check runs, dispatches connector tasks for them and, once a task is collected, stores
# its facts with provenance (ADR 0003) and evaluates the check.
class CreateCheckRunsAndFacts < ActiveRecord::Migration[8.1]
  def change
    add_index :submissions, %i[tenant_id id], unique: true

    create_table :check_runs, id: :uuid do |t|
      t.uuid :tenant_id, null: false
      t.uuid :submission_id, null: false
      t.string :check_code, null: false
      t.string :state, null: false, default: "pending"
      t.string :outcome
      t.string :reason_code
      t.jsonb :evidence_refs, null: false, default: []
      t.integer :attempt, null: false, default: 1
      t.datetime :next_run_at
      t.datetime :completed_at
      t.timestamps
    end
    add_index :check_runs, %i[submission_id check_code], unique: true
    add_index :check_runs, %i[tenant_id id], unique: true
    add_foreign_key :check_runs, :submissions, column: %i[tenant_id submission_id], primary_key: %i[tenant_id id]
    add_check_constraint :check_runs, "state IN ('pending', 'running', 'completed')", name: "check_runs_state"
    add_check_constraint :check_runs, "outcome IN ('pass', 'fail', 'warn', 'unverified')", name: "check_runs_outcome"

    change_table :connector_tasks, bulk: true do |t|
      t.uuid :check_run_id
      t.datetime :collected_at
    end
    add_foreign_key :connector_tasks, :check_runs, column: %i[tenant_id check_run_id], primary_key: %i[tenant_id id]
    add_index :connector_tasks, :completed_at, where: "status = 'done' AND collected_at IS NULL AND check_run_id IS NOT NULL",
                                               name: "index_connector_tasks_uncollected"

    create_table :facts, id: :uuid do |t|
      t.string :subject, null: false
      t.string :field, null: false
      t.jsonb :value
      t.jsonb :country_ext, null: false, default: {}
      t.string :scope, null: false
      t.uuid :tenant_id
      t.string :source, null: false
      t.string :snapshot_sha256
      t.decimal :confidence, precision: 4, scale: 3, null: false
      t.datetime :observed_at, null: false
      t.datetime :recorded_at, null: false
      t.references :connector_task, type: :uuid, foreign_key: true
      t.uuid :superseded_by_id
    end
    add_index :facts, %i[subject field observed_at]
    add_foreign_key :facts, :tenants
    add_foreign_key :facts, :facts, column: :superseded_by_id
    add_check_constraint :facts, "(scope = 'public' AND tenant_id IS NULL) OR (scope = 'tenant' AND tenant_id IS NOT NULL)",
                         name: "facts_scope"

    reversible do |direction|
      direction.up do
        execute <<~SQL
          ALTER TABLE check_runs ENABLE ROW LEVEL SECURITY;
          CREATE POLICY tenant_isolation ON check_runs TO dossier_api
            USING (tenant_id::text = current_setting('app.tenant_id', true))
            WITH CHECK (tenant_id::text = current_setting('app.tenant_id', true));
          CREATE POLICY api_inserts_pending_only ON connector_tasks AS RESTRICTIVE FOR INSERT TO dossier_api
            WITH CHECK (status = 'pending' AND attempts = 0 AND outcome IS NULL AND result IS NULL
                        AND connector IS NULL AND claimed_at IS NULL AND completed_at IS NULL
                        AND collected_at IS NULL);
          ALTER TABLE facts ENABLE ROW LEVEL SECURITY;
          CREATE POLICY public_or_own_tenant ON facts FOR SELECT TO dossier_api
            USING (scope = 'public' OR tenant_id::text = current_setting('app.tenant_id', true));
        SQL
      end
      direction.down do
        execute <<~SQL
          DROP POLICY public_or_own_tenant ON facts;
          DROP POLICY api_inserts_pending_only ON connector_tasks;
          DROP POLICY tenant_isolation ON check_runs;
        SQL
      end
    end
  end
end
