class CreateTenantsAndApiKeys < ActiveRecord::Migration[8.1]
  def change
    enable_extension "pgcrypto"

    create_table :tenants, id: :uuid do |t|
      t.string :name, null: false
      t.timestamps
    end

    create_table :api_keys, id: :uuid do |t|
      t.references :tenant, type: :uuid, null: false, foreign_key: true
      t.string :token_digest, null: false, index: { unique: true }
      t.string :prefix, null: false
      t.datetime :revoked_at
      t.timestamps
    end
  end
end
