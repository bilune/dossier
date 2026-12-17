class CreateSubmissions < ActiveRecord::Migration[8.1]
  def change
    create_table :submissions, id: :uuid do |t|
      t.references :tenant, type: :uuid, null: false, foreign_key: true
      t.string :country_code, null: false
      t.string :status, null: false, default: "pending"
      t.timestamps
    end

    reversible do |direction|
      direction.up do
        execute <<~SQL
          ALTER TABLE submissions ENABLE ROW LEVEL SECURITY;
          CREATE POLICY tenant_isolation ON submissions TO dossier_api
            USING (tenant_id::text = current_setting('app.tenant_id', true))
            WITH CHECK (tenant_id::text = current_setting('app.tenant_id', true));
        SQL
      end
      direction.down do
        execute <<~SQL
          DROP POLICY tenant_isolation ON submissions;
        SQL
      end
    end
  end
end
