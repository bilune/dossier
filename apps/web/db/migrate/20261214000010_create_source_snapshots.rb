# Index of the raw source answers kept in the evidence bucket (ADR 0003, c4.md §5.1). One row per
# distinct content: the key is its SHA-256, and every fact points at the snapshot it was read from.
class CreateSourceSnapshots < ActiveRecord::Migration[8.1]
  def change
    create_table :source_snapshots, id: false do |t|
      t.string :sha256, null: false, primary_key: true
      t.string :connector, null: false
      t.string :connector_version, null: false
      t.string :operation, null: false
      t.string :content_type, null: false
      t.string :blob_key, null: false
      t.timestamptz :fetched_at, null: false
      t.timestamptz :recorded_at, null: false
    end

    reversible do |direction|
      direction.up do
        # Facts recorded before this table existed point at snapshots that were never stored.
        execute <<~SQL
          INSERT INTO source_snapshots (sha256, connector, connector_version, operation, content_type, blob_key,
                                        fetched_at, recorded_at)
          SELECT DISTINCT ON (s->>'sha256') s->>'sha256', t.connector, s->>'connector_version', s->>'operation',
                 s->>'content_type', COALESCE(s->>'blob_key', 'unstored/' || (s->>'sha256')),
                 (s->>'fetched_at')::timestamptz, now()
          FROM facts f
          JOIN connector_tasks t ON t.id = f.connector_task_id AND jsonb_typeof(t.result->'snapshots') = 'array'
          CROSS JOIN LATERAL jsonb_array_elements(t.result->'snapshots') s
          WHERE s->>'sha256' = f.snapshot_sha256
          ON CONFLICT DO NOTHING;
        SQL
      end
    end
    add_foreign_key :facts, :source_snapshots, column: :snapshot_sha256, primary_key: :sha256
  end
end
