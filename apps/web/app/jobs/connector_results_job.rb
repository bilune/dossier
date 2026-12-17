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
      task&.then { collect(it) || true }
    end
  end

  def collect(task)
    Dossier::Tracing.in_span_from(task.trace_context, "connector_task.collect", "dossier.capability" => task.capability) do
      submission = task.check_run.submission.lock!
      result = task.trusted_result
      EntityResolver.resolve!(record_facts(task, result)) if result
      task.update!(collected_at: Time.current)
      SubmissionRun.advance!(submission)
    end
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
    rows = snapshots.uniq { it["sha256"] }.map do
      it.slice("sha256", "operation", "content_type", "connector_version", "blob_key", "fetched_at")
        .merge("connector" => task.connector, "recorded_at" => Time.current)
    end
    return if rows.empty?

    SourceSnapshot.insert_all(rows, unique_by: :sha256)
    rows.each do |row|
      SourceSnapshot.where(sha256: row["sha256"]).where("blob_key LIKE 'unstored/%'").update_all(blob_key: row["blob_key"])
    end
  end
end
