# Work for the Python connector workers (ADR 0001). Rails writes the task and collects the result;
# both payloads follow the JSON Schemas in contracts/schemas (ADR 0012).
class ConnectorTask < ApplicationRecord
  TASK_SCHEMA = Dossier::Contracts.schema("connector_task")
  RESULT_SCHEMA = Dossier::Contracts.schema("connector_result")
  DEADLINE = 2.minutes
  EXPIRED_RESULT = { scope: "public", facts: [], snapshots: [], error_detail: "deadline_exceeded", cached: false }.freeze

  # Tenants are not readable under the API role, so the foreign key alone guards this reference.
  belongs_to :tenant, optional: true
  belongs_to :check_run
  has_many :facts, dependent: :restrict_with_exception

  scope :uncollected, -> { where(status: "done", collected_at: nil).where.not(check_run_id: nil) }

  # The idempotency key names the lookup (ADR 0005, c4.md §4.1): a redelivery of the same check
  # attempt reuses it, a re-check (a new attempt) gets a new one.
  # A check run's task feeds a decision, so it reuses only answers fresh enough for one.
  def self.dispatch!(check_run:, capability:, country:, identifiers:)
    payload = { capability:, country:, identifiers:, use: "decision", trace_context: Dossier::Tracing.carrier }
    errors = TASK_SCHEMA.validate(payload.deep_stringify_keys).map { it["error"] }
    raise ArgumentError, "connector task breaks its contract: #{errors.join('; ')}" if errors.any?

    inputs = OpenSSL::Digest::SHA256.hexdigest(identifiers.to_json)
    key = OpenSSL::Digest::SHA256.hexdigest(
      [ check_run.submission_id, check_run.check_code, capability, inputs, check_run.attempt ].join(":")
    )
    create!(tenant_id: check_run.tenant_id, check_run:, run_generation: check_run.attempt, idempotency_key: key,
            deadline_at: DEADLINE.from_now, **payload)
  end

  # The result as stored, or nil when it breaks its contract; a broken result is treated as a
  # source error rather than trusted.
  def valid_result
    result if result.is_a?(Hash) && RESULT_SCHEMA.valid?(result)
  end

  # A result is trusted only if it follows its schema, carries facts only on `ok`, and every fact
  # points at a snapshot of the same result (ADR 0003); anything else is a source error.
  def trusted_result
    trusted = valid_result or return
    snapshots = trusted["snapshots"].pluck("sha256")
    return if trusted["facts"].any? && outcome != "ok"
    return unless trusted["facts"].all? { snapshots.include?(it["snapshot_sha256"]) }

    trusted
  end

  # Completes a task no worker claimed in time the way a worker would after its deadline, so the
  # collector applies it like any outage.
  def expire!
    update!(status: "done", outcome: "unavailable", result: EXPIRED_RESULT, completed_at: Time.current)
  end
end
