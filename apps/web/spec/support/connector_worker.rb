# Completes a claimed connector task the way the Python worker does (python/src/legajo/workers),
# with a result that follows contracts/schemas/connector_result.json.
module ConnectorWorkerHelpers
  SNAPSHOT = "9f2c3d1b6a0e4f5c8d7b2a1e0f9c8b7a6d5e4f3c2b1a0e9d8c7b6a5f4e3d2c1b".freeze

  def complete_task(task, outcome:, status: nil, result: nil)
    facts = status ? [ { subject: task.identifiers.first, field: "entity.status", value: status, snapshot_sha256: SNAPSHOT,
                         country_ext: {}, confidence: 1.0 } ] : []
    snapshots = status ? [ { sha256: SNAPSHOT, operation: "getPersona_v2", content_type: "text/xml",
                             fetched_at: "2026-12-14T10:00:00+00:00", connector_version: "0.1.0",
                             blob_key: "snapshots/ar_arca_ci/9f/#{SNAPSHOT}" } ] : []
    result ||= { scope: "public", facts:, snapshots:, error_detail: nil, cached: false }
    task.update!(status: "done", outcome:, connector: "ar_arca_ci", result:, completed_at: Time.current)
  end
end

RSpec.configure do |config|
  config.include ConnectorWorkerHelpers
end
