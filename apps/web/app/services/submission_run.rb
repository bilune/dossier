# The case state machine's driver (c4.md §4.1): starts a run, advances a case whenever an input
# settles, fires re-checks and repairs stuck cases. Every entry point locks the submission first and
# its check runs second, so concurrent jobs cannot deadlock.
module SubmissionRun
  class InvalidStatus < StandardError; end

  # The submission's policy cannot run: it left the pack, or it auto-approves and the tenant is not
  # (or no longer) enabled for that (ADR 0007).
  class InvalidPolicy < StandardError
    attr_reader :code

    def initialize(message, code:)
      super(message)
      @code = code
    end
  end

  DECIDABLE = %w[processing needs_review].freeze

  class InvalidResponse < StandardError
    attr_reader :field

    def initialize(message, field: "document_ids")
      super(message)
      @field = field
    end
  end

  # The tenant's auto-approve flag comes from the caller, which authenticated the tenant: the API
  # role cannot read tenants.
  def self.start!(submission, auto_approve_enabled: false)
    submission.with_lock do
      raise InvalidStatus, "only a pending submission can run" unless submission.status == "pending"

      Dossier::Tracing.tracer.in_span("verification.run", attributes: span_attributes(submission)) do
        pack = Dossier::CountryPack.for(submission.country_code)
        policy = runnable_policy(submission, pack, auto_approve_enabled)
        submission.update!(policy_id: policy.id, pack_version: pack.version, reference_date: Rails.configuration.x.reference_date || Date.current,
                           trace_context: Dossier::Tracing.carrier)
        submission.transition_to!("processing")
        CheckPlanner.plan!(submission, pack:, policy:)
        advance!(submission)
      end
    end
  end

  def self.runnable_policy(submission, pack, auto_approve_enabled)
    policy = pack.policy(submission.policy_id || pack.default_policy_id)
    if policy.auto_approve && !auto_approve_enabled
      raise InvalidPolicy.new("policy #{policy.id} auto-approves, which is not enabled for this account", code: "auto_approve_not_enabled")
    end

    policy
  rescue Dossier::CountryPack::UnknownPolicy
    raise InvalidPolicy.new("policy #{submission.policy_id} is no longer in the #{submission.country_code} pack", code: "unknown_policy")
  end

  # Starts the derived checks whose documents settled, evaluates every running check whose inputs are
  # settled, then decides once all are completed.
  # Idempotent: calling it again with nothing new changes nothing. A case pinned to a pack version
  # that is no longer deployed is left untouched and reported, so its results still commit and other
  # cases keep moving; the invariant checker keeps reporting it until someone intervenes.
  def self.advance!(submission)
    submission.with_lock do
      pack = begin
        submission.pinned_pack
      rescue Dossier::CountryPack::VersionMismatch => error
        next Rails.logger.error("pack_version_mismatch submission=#{submission.public_id} #{error.message}")
      end
      # Document checks first: a derived check starts from, and reads, the documents they accept.
      document_checks, others = submission.check_runs.running.order(:check_code).partition(&:document_type)
      document_checks.each { evaluate!(it, pack) }
      started = submission.check_runs.waiting.order(:check_code).select { CheckPlanner.start_when_ready!(it, pack) }
      (others + started).each { evaluate!(it, pack) }
      decide!(submission)
    end
  end

  def self.recheck!(submission, check_run)
    submission.with_lock do
      next check_run.update!(next_run_at: nil) if submission.terminal?

      in_trace(submission, "verification.recheck") do
        check_run.restart!
        CheckPlanner.dispatch!(check_run)
      end
    end
  end

  # Answers the case's open RFI with documents uploaded since it opened: only the checks reading their
  # types run again, then the case is back in processing (argentina.md "The pending_rfi loop").
  # Returns false, having expired the RFI, when the answer arrives past its deadline.
  def self.answer_rfi!(submission, document_ids)
    submission.with_lock do
      in_trace(submission, "verification.rfi_answer") do
        rfi = submission.rfis.open.first
        raise InvalidStatus, "only a submission in pending_rfi can answer an RFI" unless submission.status == "pending_rfi" && rfi
        next expire_rfi!(submission, rfi) && false if rfi.expires_at <= Time.current

        pack = pinned_pack!(submission)
        documents = response_documents(submission, rfi, document_ids)
        rfi.answer!(documents)
        supersede_failed_uploads!(submission, rfi, documents, pack.rule_pack)
        replan_checks!(submission, pack, documents.map(&:document_type).uniq)
        submission.transition_to!("processing")
        advance!(submission)
        true
      end
    end
  end

  # Work done for a case after its run started joins the run's trace.
  def self.in_trace(submission, name, &) = Dossier::Tracing.in_span_from(submission.trace_context, name, span_attributes(submission), &)

  def self.expire_rfi!(submission, rfi)
    submission.with_lock do
      rfi.expire!
      submission.transition_to!("needs_review")
    end
  end

  # A case in processing must wait on something: an uncollected task, a pending document or a timer.
  # A case in pending_rfi must have an open RFI.
  def self.stuck?(submission)
    return submission.rfis.open.none? if submission.status == "pending_rfi"
    return false unless submission.status == "processing"

    check_runs = submission.check_runs.to_a
    return false if check_runs.any?(&:next_run_at)

    check_runs.reject { it.state == "completed" }.none? { waiting?(submission, it) }
  rescue Dossier::CountryPack::VersionMismatch => error
    # advance! leaves such a case alone; reporting it is enough.
    Rails.logger.error("pack_version_mismatch submission=#{submission.public_id} #{error.message}")
    false
  end

  def self.repair!(submission)
    submission.with_lock do
      next submission.transition_to!("needs_review") if submission.status == "pending_rfi"

      in_trace(submission, "verification.repair") do
        submission.check_runs.running.each do |check_run|
          CheckPlanner.dispatch!(check_run) if check_run.document_type.nil? && check_run.current_tasks.none?
        end
        advance!(submission)
      end
    end
  end

  def self.decide!(submission)
    return unless DECIDABLE.include?(submission.status)

    check_runs = submission.check_runs.to_a
    return unless check_runs.all? { it.state == "completed" }

    decision = CaseDecider.decide!(submission, check_runs) or return
    Rfi.open!(submission, items: decision.rfi_items, opened_by: "rule", decision:) if decision.outcome == "pending_rfi"
    submission.transition_to!(decision.outcome)
    submission.check_runs.with_timer.update_all(next_run_at: nil, updated_at: Time.current) if submission.terminal?
  end

  def self.waiting?(submission, check_run)
    if check_run.state == "pending"
      submission.documents.pending.exists?(document_type: submission.pinned_pack.checks.fetch(check_run.check_code).documents)
    elsif check_run.document_type
      submission.documents.pending.exists?(document_type: check_run.document_type)
    else
      check_run.current_tasks.exists?(collected_at: nil)
    end
  end

  # A re-check that was in flight when the case reached a final status (a reviewer decided it)
  # completes without scheduling another.
  def self.evaluate!(check_run, pack)
    result = CheckEvaluator.call(check_run, pack.rule_pack, pack) or return
    next_run_at = Recheck.next_run_at(check_run.attempt, result.evaluation) unless check_run.submission.terminal?
    check_run.complete!(outcome: result.evaluation.outcome, reason_code: result.evaluation.reason_code,
                        evidence_refs: result.evidence_refs, evaluated_inputs: result.inputs, next_run_at:)
  end

  # The document checks of the answered types run again (an optional type answered for the first time
  # gets one), and every derived check reading one of them, even mid re-check, waits to be started
  # from the new documents.
  def self.replan_checks!(submission, pack, types)
    existing = submission.check_runs.where(check_code: types.map { CheckRun.document_code(it) }).to_a
    existing.each(&:restart!)
    (types - existing.map(&:document_type)).each do |type|
      CheckRun.create!(tenant_id: submission.tenant_id, submission:, check_code: CheckRun.document_code(type), state: "running")
    end
    derived = pack.checks.select { |_, check| check.derived? && check.documents.intersect?(types) }.keys
    submission.check_runs.where(check_code: derived, state: %w[completed running]).find_each(&:replan!)
  end

  def self.response_documents(submission, rfi, document_ids)
    ids = document_ids.map { Dossier::PublicId.parse(Document.public_id_prefix, it) || raise(InvalidResponse, "#{it} is not a document") }
    documents = submission.documents.without_content.where(id: ids).to_a
    raise InvalidResponse, "unknown documents" unless documents.size == ids.uniq.size
    raise InvalidResponse, "documents must be uploaded after the RFI opened" unless documents.all? { it.created_at >= rfi.created_at }
    unless (documents.map(&:document_type) - rfi.requested_document_types).empty?
      raise InvalidResponse, "documents must be of a type the RFI requested"
    end
    # A type with a single document is evaluated on its latest upload, so that is the one to answer with.
    stale = documents.reject { Document::MULTI_INSTANCE_TYPES.include?(it.document_type) }
                     .find { Document.current(submission, it.document_type).first&.id != it.id }
    raise InvalidResponse, "#{stale.public_id} is not the latest #{stale.document_type} uploaded" if stale

    documents
  end

  # Uploads of a multi-document type (DNIs) from before the RFI that fail on their own are set aside
  # when the answer brings new ones of that type; the others keep counting. They were all settled
  # when the case was decided.
  def self.supersede_failed_uploads!(submission, rfi, documents, rule_pack)
    types = documents.map(&:document_type).uniq.intersection(Document::MULTI_INSTANCE_TYPES)
    return if types.empty?

    types.each do |type|
      earlier = Document.current(submission, type).select { it.created_at < rfi.created_at && it.settled? }
      failed = earlier.select { CheckEvaluator.document_outcome(rule_pack, CheckRun.document_code(type), it) == "fail" }
      Document.where(id: failed.map(&:id)).update_all(superseded_at: Time.current, updated_at: Time.current)
    end
  end

  def self.pinned_pack!(submission)
    submission.pinned_pack
  rescue Dossier::CountryPack::VersionMismatch => error
    raise InvalidStatus, error.message
  end

  def self.span_attributes(submission)
    { "dossier.submission_id" => submission.public_id, "dossier.tenant_id" => submission.tenant_id,
      "dossier.country" => submission.country_code }
  end
  private_class_method :decide!, :waiting?, :evaluate!, :replan_checks!, :response_documents, :supersede_failed_uploads!, :pinned_pack!, :span_attributes
end
