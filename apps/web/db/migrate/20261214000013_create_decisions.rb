# The decision engine (#22): what each check was evaluated on, and an append-only record of every
# case decision that replays to the same outcome (ADR 0007).
class CreateDecisions < ActiveRecord::Migration[8.1]
  def change
    add_column :check_runs, :evaluated_inputs, :jsonb

    create_table :decisions, id: :uuid do |t|
      t.uuid :tenant_id, null: false
      t.uuid :submission_id, null: false
      t.string :outcome, null: false
      t.string :rule_pack, null: false
      t.string :pack_version, null: false
      t.string :policy_id, null: false
      t.integer :policy_version, null: false
      t.boolean :auto_approve, null: false
      t.datetime :evaluated_at, null: false
      t.jsonb :checks, null: false
      t.string :inputs_sha256, null: false
      t.jsonb :blockers, null: false, default: []
      t.jsonb :rfi_items, null: false, default: []
      t.datetime :created_at, null: false
    end
    add_index :decisions, %i[submission_id created_at]
    add_foreign_key :decisions, :submissions, column: %i[tenant_id submission_id], primary_key: %i[tenant_id id]
    add_check_constraint :decisions, "outcome IN ('approved', 'rejected', 'needs_review', 'pending_rfi')", name: "decisions_outcome"

    reversible do |direction|
      direction.up do
        # Runs started before policies were pinned planned a single check, so no policy describes them.
        if select_value("SELECT count(*) FROM submissions WHERE status <> 'pending' AND policy_id IS NULL").to_i.positive?
          raise "submissions started before policy pinning exist; reset the database (bin/rails db:reset)"
        end
        execute <<~SQL
          ALTER TABLE decisions ENABLE ROW LEVEL SECURITY;
          CREATE POLICY tenant_isolation ON decisions TO dossier_api
            USING (tenant_id::text = current_setting('app.tenant_id', true))
            WITH CHECK (tenant_id::text = current_setting('app.tenant_id', true));
        SQL
      end
      direction.down do
        execute "DROP POLICY tenant_isolation ON decisions;"
      end
    end
  end
end
