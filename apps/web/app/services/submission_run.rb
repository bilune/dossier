# The case state machine's driver (c4.md §4.1): starts a run, advances a case whenever an input
# settles, fires re-checks and repairs stuck cases. Every entry point locks the submission first and
# its check runs second, so concurrent jobs cannot deadlock.
module SubmissionRun
  class InvalidStatus < StandardError; end

  DECIDABLE = %w[processing needs_review].freeze

  def self.start!(submission)
    submission.with_lock do
      raise InvalidStatus, "only a pending submission can run" unless submission.status == "pending"

      Legajo::Tracing.tracer.in_span("verification.run", attributes: span_attributes(submission)) do
        pack = Legajo::CountryPack.for(submission.country_code)
        policy = pack.policy
        submission.update!(policy_id: policy.id, pack_version: pack.version, reference_date: Date.current)
        submission.transition_to!("processing")
        CheckPlanner.plan!(submission, pack:, policy:)
        advance!(submission)
      end
    end
  end

  # Evaluates every running check whose inputs are settled, then decides once all are completed.
  # Idempotent: calling it again with nothing new changes nothing. A case pinned to a pack version
  # that is no longer deployed is left untouched and reported, so its results still commit and other
  # cases keep moving; the invariant checker keeps reporting it until someone intervenes.
  def self.advance!(submission)
    submission.with_lock do
      rule_pack = begin
        submission.pinned_pack.rule_pack
      rescue Legajo::CountryPack::VersionMismatch => error
        next Rails.logger.error("pack_version_mismatch submission=#{submission.public_id} #{error.message}")
      end
      submission.check_runs.running.order(:check_code).each do |check_run|
        result = CheckEvaluator.call(check_run, rule_pack) or next
        check_run.complete!(outcome: result.evaluation.outcome, reason_code: result.evaluation.reason_code,
                            evidence_refs: result.evidence_refs, evaluated_inputs: result.inputs,
                            next_run_at: Recheck.next_run_at(check_run.attempt, result.evaluation))
      end
      decide!(submission)
    end
  end

  def self.recheck!(submission, check_run)
    submission.with_lock do
      next check_run.update!(next_run_at: nil) if submission.terminal?

      Legajo::Tracing.tracer.in_span("verification.recheck", attributes: span_attributes(submission)) do
        check_run.restart!
        CheckPlanner.dispatch!(check_run)
      end
    end
  end

  # A case in processing must wait on something: an uncollected task, a pending document or a timer.
  def self.stuck?(submission)
    return false unless submission.status == "processing"

    check_runs = submission.check_runs.to_a
    return false if check_runs.any?(&:next_run_at)

    check_runs.select { it.state == "running" }.none? { waiting?(submission, it) }
  end

  def self.repair!(submission)
    submission.with_lock do
      submission.check_runs.running.each do |check_run|
        CheckPlanner.dispatch!(check_run) if check_run.document_type.nil? && check_run.current_tasks.none?
      end
      advance!(submission)
    end
  end

  def self.decide!(submission)
    return unless DECIDABLE.include?(submission.status)

    check_runs = submission.check_runs.to_a
    return unless check_runs.all? { it.state == "completed" }

    submission.transition_to!(CaseDecider.decide!(submission, check_runs).outcome)
    submission.check_runs.with_timer.update_all(next_run_at: nil, updated_at: Time.current) if submission.terminal?
  end

  def self.waiting?(submission, check_run)
    if check_run.document_type
      submission.documents.pending.exists?(document_type: check_run.document_type)
    else
      check_run.current_tasks.exists?(collected_at: nil)
    end
  end

  def self.span_attributes(submission)
    { "legajo.submission_id" => submission.public_id, "legajo.tenant_id" => submission.tenant_id,
      "legajo.country" => submission.country_code }
  end
  private_class_method :decide!, :waiting?, :span_attributes
end
