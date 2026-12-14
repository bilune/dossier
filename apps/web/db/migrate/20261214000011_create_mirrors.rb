# Local mirrors of bulk sources, written by the Python mirror refresh job. A refresh loads records
# under a new load and moves the source's pointer in mirror_current to it in one transaction, so
# readers that join through the pointer never see a half-loaded list. Public data: the API role has
# no privilege on these tables.
class CreateMirrors < ActiveRecord::Migration[8.1]
  def change
    create_table :mirror_loads do |t|
      t.string :source, null: false
      t.string :status, null: false, default: "loading"
      t.string :snapshot_sha256
      t.string :snapshot_operation
      t.string :snapshot_content_type
      t.string :snapshot_blob_key
      t.string :connector_version
      t.timestamptz :fetched_at
      t.date :source_date
      t.integer :record_count
      t.string :error
      t.timestamptz :started_at, null: false
      t.timestamptz :finished_at
    end
    add_index :mirror_loads, %i[source started_at]
    add_check_constraint :mirror_loads, "status IN ('loading', 'ready', 'failed')", name: "mirror_loads_status"
    add_check_constraint :mirror_loads, "status <> 'ready' OR (snapshot_sha256 IS NOT NULL AND snapshot_blob_key IS NOT NULL)",
                         name: "mirror_loads_ready_has_snapshot"

    create_table :mirror_current, id: false do |t|
      t.string :source, null: false, primary_key: true
      t.references :load, null: false, foreign_key: { to_table: :mirror_loads }, index: false
      t.timestamptz :swapped_at, null: false
    end

    create_table :mirror_records, id: false do |t|
      t.references :load, null: false, foreign_key: { to_table: :mirror_loads, on_delete: :cascade }, index: false
      t.string :kind, null: false
      t.string :key, null: false
      t.jsonb :data, null: false
    end
    add_index :mirror_records, %i[load_id kind key]
  end
end
