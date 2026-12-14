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
      check_run = task.check_run
      submission = check_run.submission.lock!
      result = trusted_result(task)
      facts = result ? record_facts(task, result) : []
      evaluation = BusinessExistence.evaluate(result ? task.outcome : "invalid_result", status_fact(facts, submission))
      check_run.complete!(outcome: evaluation.outcome, reason_code: evaluation.reason_code, evidence_refs: evidence(facts))
      task.update!(collected_at: Time.current)
      SubmissionRun.finish!(submission)
    end
  end

  # A result is trusted only if it follows its schema, carries facts only on `ok`, and every fact
  # points at a snapshot of the same result (ADR 0003); anything else is a source error.
  def trusted_result(task)
    result = task.valid_result or return
    snapshots = result["snapshots"].pluck("sha256")
    return if result["facts"].any? && task.outcome != "ok"
    return unless result["facts"].all? { snapshots.include?(it["snapshot_sha256"]) }

    result
  end

  def record_facts(task, result)
    record_snapshots(task, result["snapshots"])
    observed_at = result["snapshots"].to_h { [ it["sha256"], it["fetched_at"] ] }
    tenant_id = task.tenant_id if result["scope"] == "tenant"
    result["facts"].map do |fact|
      Fact.create!(
        subject: Fact.subject_key(*fact["subject"]), field: fact["field"], value: fact["value"],
        country_ext: fact["country_ext"], scope: result["scope"], tenant_id:, source: task.connector,
        snapshot_sha256: fact["snapshot_sha256"], confidence: fact["confidence"], connector_task: task,
        observed_at: observed_at.fetch(fact["snapshot_sha256"]), recorded_at: Time.current
      )
    end
  end

  # Same bytes, same snapshot: a content address seen before keeps its first row, unless that row is
  # a placeholder for evidence recorded before the bucket existed and this one is really stored.
  def record_snapshots(task, snapshots)
    return if snapshots.empty?

    rows = snapshots.map do
      it.slice("sha256", "operation", "content_type", "connector_version", "blob_key", "fetched_at")
        .merge("connector" => task.connector, "recorded_at" => Time.current)
    end
    SourceSnapshot.upsert_all(rows, unique_by: :sha256, on_duplicate: Arel.sql(<<~SQL.squish))
      blob_key = CASE WHEN source_snapshots.blob_key LIKE 'unstored/%' THEN EXCLUDED.blob_key
                      ELSE source_snapshots.blob_key END
    SQL
  end

  # Only a single status about the submission's own CUIT counts; anything else leaves it unknown.
  def status_fact(facts, submission)
    candidates = facts.select { it.field == "entity.status" && it.subject == Fact.subject_key("ar.cuit", submission.tax_id) }
    candidates.first if candidates.map(&:value).uniq.size == 1
  end

  def evidence(facts)
    facts.map { { fact_id: it.id, snapshot_sha256: it.snapshot_sha256 } }
  end
end
