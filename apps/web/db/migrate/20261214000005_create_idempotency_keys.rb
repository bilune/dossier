# Stored responses of POST requests sent with an Idempotency-Key, written in the same transaction as
# the request's effect so a replay never sees an effect without its response or the reverse.
class CreateIdempotencyKeys < ActiveRecord::Migration[8.1]
  def change
    create_table :idempotency_keys, id: :uuid do |t|
      t.references :tenant, type: :uuid, null: false, foreign_key: true, index: false
      t.string :key, null: false
      t.string :request_digest, null: false
      t.integer :response_status
      t.text :response_body
      t.timestamps
    end
    add_index :idempotency_keys, %i[tenant_id key], unique: true

    reversible do |direction|
      direction.up do
        execute <<~SQL
          ALTER TABLE idempotency_keys ENABLE ROW LEVEL SECURITY;
          CREATE POLICY tenant_isolation ON idempotency_keys TO dossier_api
            USING (tenant_id::text = current_setting('app.tenant_id', true))
            WITH CHECK (tenant_id::text = current_setting('app.tenant_id', true));
        SQL
      end
      direction.down do
        execute "DROP POLICY tenant_isolation ON idempotency_keys;"
      end
    end
  end
end
