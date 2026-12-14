# The use a task's answer serves selects the connector's freshness window; the index serves the
# worker's lookup of the latest source answer (identifiers hashed, since their size is unbounded).
class AddUseToConnectorTasks < ActiveRecord::Migration[8.1]
  def change
    add_column :connector_tasks, :use, :string, null: false, default: "decision"
    add_check_constraint :connector_tasks, "use IN ('decision', 'prefill', 'monitoring')", name: "connector_tasks_use"
    add_index :connector_tasks, "connector, capability, md5(identifiers::text), completed_at",
              where: "outcome = 'ok' AND result->>'cached' = 'false'", name: "index_connector_tasks_reusable"

    reversible do |direction|
      direction.up do
        execute <<~SQL
          UPDATE connector_tasks SET result = result || '{"cached": false}'
          WHERE result IS NOT NULL AND NOT result ? 'cached';
        SQL
      end
    end
  end
end
