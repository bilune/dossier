# Completes a claimed connector task the way the Python worker does (python/src/legajo/workers),
# with a result that follows contracts/schemas/connector_result.json.
module ConnectorWorkerHelpers
  SNAPSHOT = "9f2c3d1b6a0e4f5c8d7b2a1e0f9c8b7a6d5e4f3c2b1a0e9d8c7b6a5f4e3d2c1b".freeze

  # `status` is shorthand for an entity.status fact; `facts` maps further fields to values.
  def complete_task(task, outcome:, status: nil, facts: {}, result: nil)
    facts = facts.merge("entity.status" => status) if status
    fact_rows = facts.map do |field, value|
      { subject: task.identifiers.first, field:, value:, snapshot_sha256: SNAPSHOT, country_ext: {}, confidence: 1.0 }
    end
    snapshots = fact_rows.any? ? [ { sha256: SNAPSHOT, operation: "getPersona_v2", content_type: "text/xml",
                                     fetched_at: "2026-12-14T10:00:00+00:00", connector_version: "0.1.0",
                                     blob_key: "snapshots/ar_arca_ci/9f/#{SNAPSHOT}" } ] : []
    result ||= { scope: "public", facts: fact_rows, snapshots:, error_detail: nil, cached: false }
    task.update!(status: "done", outcome:, connector: "ar_arca_ci", result:, completed_at: Time.current)
  end

  # Completes every other pending task as not found (no listing, no registry record, no debts), so
  # the task under test is the only one that can change the decision.
  def complete_other_tasks(except: nil)
    ConnectorTask.where(status: "pending").where.not(id: except).find_each { complete_task(it, outcome: "not_found") }
  end

  def tax_status_task(submission)
    ConnectorTask.joins(:check_run).find_by!(capability: "entity.tax_status", check_run: { submission_id: submission.id },
                                             status: "pending")
  end
end

RSpec.configure do |config|
  config.include ConnectorWorkerHelpers
end
