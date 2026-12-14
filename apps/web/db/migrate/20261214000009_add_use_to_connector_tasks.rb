# The use a task's answer serves selects the connector's freshness window; the index serves the
# worker's lookup of the latest fresh result.
class AddUseToConnectorTasks < ActiveRecord::Migration[8.1]
  def change
    add_column :connector_tasks, :use, :string, null: false, default: "decision"
    add_check_constraint :connector_tasks, "use IN ('decision', 'prefill', 'monitoring')", name: "connector_tasks_use"
    add_index :connector_tasks, %i[connector capability identifiers completed_at], where: "outcome = 'ok'",
                                                                                   name: "index_connector_tasks_reusable"
  end
end
