# Runs every second as the database owner (config/recurring.yml): applies each completed connector
# task in one transaction, so its facts, the check outcome and the status change commit together.
class ConnectorResultsJob < ApplicationJob
  BATCH_SIZE = 100

  def perform
    BATCH_SIZE.times { collect_next or break }
  end

  private

  def collect_next
    ConnectorTask.transaction do
      task = ConnectorTask.uncollected.order(:completed_at).lock("FOR UPDATE SKIP LOCKED").first
      task&.then { collect(it) }
    end
  end

  def collect(task)
    Legajo::Tracing.in_span_from(task.trace_context, "connector_task.collect", "legajo.capability" => task.capability) do
      result = task.valid_result
      facts = result ? record_facts(task, result) : []
      check_run = task.check_run
      status_fact = facts.find { it.field == "entity.status" }
      evaluation = BusinessExistence.evaluate(result ? task.outcome : "invalid_result", status_fact)
      check_run.complete!(outcome: evaluation.outcome, reason_code: evaluation.reason_code, evidence_refs: evidence(facts))
      task.update!(collected_at: Time.current)
      SubmissionRun.finish!(check_run.submission.lock!)
    end
  end

  def record_facts(task, result)
    observed_at = result["snapshots"].to_h { [ it["sha256"], it["fetched_at"] ] }
    tenant_id = task.tenant_id if result["scope"] == "tenant"
    result["facts"].map do |fact|
      Fact.create!(
        subject: Fact.subject_key(*fact["subject"]), field: fact["field"], value: fact["value"],
        country_ext: fact["country_ext"], scope: result["scope"], tenant_id:, source: task.connector,
        snapshot_sha256: fact["snapshot_sha256"], confidence: fact["confidence"], connector_task: task,
        observed_at: observed_at.fetch(fact["snapshot_sha256"], task.completed_at), recorded_at: Time.current
      )
    end
  end

  def evidence(facts)
    facts.map { { fact_id: it.id, snapshot_sha256: it.snapshot_sha256 } }
  end
end
