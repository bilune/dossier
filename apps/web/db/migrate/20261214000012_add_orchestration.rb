# The orchestrator (#21): documents a run extracts, the check attempt each connector task belongs to,
# the policy and pack a run pinned, and the invariant checker's repair stamp.
class AddOrchestration < ActiveRecord::Migration[8.1]
  def change
    change_table :submissions, bulk: true do |t|
      t.string :policy_id
      t.string :pack_version
      t.datetime :repaired_at
      # Expiry findings are relative to this date, fixed when the run starts.
      t.date :reference_date
    end

    add_column :connector_tasks, :run_generation, :integer, null: false, default: 1
    # The connector inputs resolved when the check was planned, so re-checks ask the same questions
    # whatever pack version is deployed later.
    add_column :check_runs, :inputs, :jsonb, null: false, default: []
    add_index :check_runs, :next_run_at, where: "next_run_at IS NOT NULL"
    add_index :connector_tasks, :deadline_at, where: "status = 'pending'", name: "index_connector_tasks_pending_deadline"

    # The PDF bytes stay in Postgres in the prototype instead of the evidence bucket (ADR 0017).
    create_table :documents, id: :uuid do |t|
      t.uuid :tenant_id, null: false
      t.uuid :submission_id, null: false
      t.string :document_type, null: false
      t.string :sha256, null: false
      t.integer :byte_size, null: false
      t.binary :content, null: false
      t.string :status, null: false, default: "pending"
      t.integer :attempts, null: false, default: 0
      t.datetime :next_attempt_at
      t.jsonb :validation
      t.jsonb :extraction
      t.datetime :settled_at
      t.timestamps
    end
    add_index :documents, %i[submission_id document_type created_at]
    add_index :documents, :next_attempt_at, where: "status = 'pending'", name: "index_documents_pending"
    add_foreign_key :documents, :submissions, column: %i[tenant_id submission_id], primary_key: %i[tenant_id id]
    add_check_constraint :documents, "status IN ('pending', 'extracted', 'rejected', 'failed')", name: "documents_status"

    reversible do |direction|
      direction.up do
        execute <<~SQL
          UPDATE check_runs SET inputs = planned.inputs
          FROM (SELECT check_run_id, jsonb_agg(DISTINCT jsonb_build_object('capability', capability, 'identifiers', identifiers)) AS inputs
                FROM connector_tasks WHERE check_run_id IS NOT NULL GROUP BY check_run_id) planned
          WHERE planned.check_run_id = check_runs.id;
          ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
          CREATE POLICY tenant_isolation ON documents TO dossier_api
            USING (tenant_id::text = current_setting('app.tenant_id', true))
            WITH CHECK (tenant_id::text = current_setting('app.tenant_id', true));
          CREATE POLICY api_inserts_pending_only ON documents AS RESTRICTIVE FOR INSERT TO dossier_api
            WITH CHECK (status = 'pending' AND attempts = 0 AND next_attempt_at IS NULL AND validation IS NULL
                        AND extraction IS NULL AND settled_at IS NULL);
        SQL
      end
      direction.down do
        execute <<~SQL
          DROP POLICY api_inserts_pending_only ON documents;
          DROP POLICY tenant_isolation ON documents;
        SQL
      end
    end
  end
end
