# Reviewer decisions on cases waiting for a person (#26): append-only, one row per action.
class CreateReviews < ActiveRecord::Migration[8.1]
  def change
    create_table :reviews, id: :uuid do |t|
      t.uuid :tenant_id, null: false
      t.uuid :submission_id, null: false
      t.uuid :rfi_id
      t.string :action, null: false
      t.text :reason, null: false
      t.string :reviewer, null: false
      t.string :channel, null: false
      t.string :previous_status, null: false
      t.datetime :created_at, null: false
    end
    add_index :reviews, %i[submission_id created_at]
    add_foreign_key :reviews, :submissions, column: %i[tenant_id submission_id], primary_key: %i[tenant_id id]
    add_foreign_key :reviews, :rfis
    add_check_constraint :reviews, "action IN ('approve', 'reject', 'request_information')", name: "reviews_action"
    add_check_constraint :reviews, "channel IN ('console', 'api')", name: "reviews_channel"
    add_check_constraint :reviews, "length(btrim(reason)) > 0 AND length(btrim(reviewer)) > 0", name: "reviews_attributed"

    reversible do |direction|
      direction.up do
        execute <<~SQL
          ALTER TABLE reviews ENABLE ROW LEVEL SECURITY;
          CREATE POLICY tenant_isolation ON reviews TO dossier_api
            USING (tenant_id::text = current_setting('app.tenant_id', true))
            WITH CHECK (tenant_id::text = current_setting('app.tenant_id', true));
        SQL
      end
      direction.down do
        execute "DROP POLICY tenant_isolation ON reviews;"
      end
    end
  end
end
