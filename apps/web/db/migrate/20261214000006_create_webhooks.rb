# Transactional outbox and webhook delivery (ADR 0020). Events are written in the transaction of the
# change they describe; an owner-run job fans them out into deliveries and sends them.
class CreateWebhooks < ActiveRecord::Migration[8.1]
  TABLES = %i[webhook_endpoints outbox_events webhook_deliveries].freeze

  def change
    create_table :webhook_endpoints, id: :uuid do |t|
      t.references :tenant, type: :uuid, null: false, foreign_key: true
      t.string :url, null: false
      t.string :signing_secret, null: false
      t.datetime :disabled_at
      t.timestamps
    end

    create_table :outbox_events, id: :uuid do |t|
      t.references :tenant, type: :uuid, null: false, foreign_key: true
      t.string :event_type, null: false
      t.uuid :subject_id, null: false
      t.jsonb :payload, null: false
      t.datetime :published_at
      t.timestamps
    end
    add_index :outbox_events, :created_at, where: "published_at IS NULL", name: "index_outbox_events_unpublished"

    create_table :webhook_deliveries, id: :uuid do |t|
      t.references :tenant, type: :uuid, null: false, foreign_key: true, index: false
      t.references :outbox_event, type: :uuid, null: false
      t.references :webhook_endpoint, type: :uuid, null: false
      t.string :status, null: false, default: "pending"
      t.integer :attempts, null: false, default: 0
      t.datetime :next_attempt_at, null: false, default: -> { "now()" }
      t.integer :last_response_code
      t.string :last_error
      t.datetime :delivered_at
      t.timestamps
    end
    add_index :webhook_deliveries, :next_attempt_at, where: "status = 'pending'", name: "index_webhook_deliveries_due"
    # Tenant-qualified foreign keys: a delivery can only point at its own tenant's event and endpoint.
    add_index :outbox_events, %i[tenant_id id], unique: true
    add_index :webhook_endpoints, %i[tenant_id id], unique: true
    add_foreign_key :webhook_deliveries, :outbox_events, column: %i[tenant_id outbox_event_id], primary_key: %i[tenant_id id]
    add_foreign_key :webhook_deliveries, :webhook_endpoints, column: %i[tenant_id webhook_endpoint_id], primary_key: %i[tenant_id id]
    add_check_constraint :webhook_deliveries, "status IN ('pending', 'delivered', 'failed')", name: "webhook_deliveries_status"

    reversible do |direction|
      direction.up do
        TABLES.each do |table|
          execute <<~SQL
            ALTER TABLE #{table} ENABLE ROW LEVEL SECURITY;
            CREATE POLICY tenant_isolation ON #{table} TO dossier_api
              USING (tenant_id::text = current_setting('app.tenant_id', true))
              WITH CHECK (tenant_id::text = current_setting('app.tenant_id', true));
          SQL
        end
      end
      direction.down do
        TABLES.each { |table| execute "DROP POLICY tenant_isolation ON #{table};" }
      end
    end
  end
end
