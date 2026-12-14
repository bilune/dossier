# Shared state of the connector resilience guard (ADR 0017 P-2), written by the Python workers. Not
# tenant data: the API role has no privilege on these tables.
class CreateResilienceState < ActiveRecord::Migration[8.1]
  def change
    create_table :connector_breakers, id: false do |t|
      t.string :connector, null: false, primary_key: true
      t.string :state, null: false, default: "closed"
      t.integer :consecutive_failures, null: false, default: 0
      t.timestamptz :opened_at
      t.timestamptz :updated_at, null: false
    end
    add_check_constraint :connector_breakers, "state IN ('closed', 'open', 'half_open')", name: "connector_breakers_state"

    create_table :rate_buckets, id: false do |t|
      t.string :key, null: false, primary_key: true
      t.float :tokens, null: false
      t.timestamptz :refilled_at, null: false
    end

    create_table :connector_health, id: false do |t|
      t.string :connector, null: false, primary_key: true
      t.boolean :healthy, null: false
      t.integer :latency_ms, null: false
      t.string :detail, null: false
      t.timestamptz :checked_at, null: false
    end
  end
end
