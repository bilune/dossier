# Requests for information (#34): what a case asks the applicant for, and until when.
class CreateRfis < ActiveRecord::Migration[8.1]
  def change
    add_column :decisions, :rfi_allowed, :boolean, null: false, default: false
    add_index :decisions, %i[tenant_id submission_id id], unique: true
    # A DNI that failed is set aside when an RFI answer brings another one.
    add_column :documents, :superseded_at, :datetime

    create_table :rfis, id: :uuid do |t|
      t.uuid :tenant_id, null: false
      t.uuid :submission_id, null: false
      t.uuid :decision_id
      t.string :status, null: false, default: "open"
      t.string :opened_by, null: false
      t.jsonb :items, null: false
      t.jsonb :document_ids, null: false, default: []
      t.datetime :expires_at, null: false
      t.datetime :answered_at
      t.datetime :expired_at
      t.timestamps
    end
    add_index :rfis, :submission_id
    add_index :rfis, :submission_id, unique: true, where: "status = 'open'", name: "index_rfis_one_open_per_submission"
    add_index :rfis, :expires_at, where: "status = 'open'"
    add_foreign_key :rfis, :submissions, column: %i[tenant_id submission_id], primary_key: %i[tenant_id id]
    add_foreign_key :rfis, :decisions, column: %i[tenant_id submission_id decision_id], primary_key: %i[tenant_id submission_id id]
    add_check_constraint :rfis, "status IN ('open', 'answered', 'expired')", name: "rfis_status"
    add_check_constraint :rfis, "opened_by IN ('rule', 'analyst')", name: "rfis_opened_by"

    reversible do |direction|
      direction.up do
        execute <<~SQL
          ALTER TABLE rfis ENABLE ROW LEVEL SECURITY;
          CREATE POLICY tenant_isolation ON rfis TO dossier_api
            USING (tenant_id::text = current_setting('app.tenant_id', true))
            WITH CHECK (tenant_id::text = current_setting('app.tenant_id', true));
        SQL
      end
      direction.down do
        execute "DROP POLICY tenant_isolation ON rfis;"
      end
    end
  end
end
