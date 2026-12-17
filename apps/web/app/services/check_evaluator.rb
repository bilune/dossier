# Evaluates a running check once its inputs are settled: captures them as JSON (the connector tasks
# of its current attempt, or the current documents of its type) and hands that to the rule pack, so
# a recorded decision can be replayed from exactly what was evaluated.
module CheckEvaluator
  Result = Data.define(:evaluation, :inputs, :evidence_refs)

  WORST_FIRST = %w[invalid_result parse_error invalid_input rate_limited unavailable ok not_found].freeze

  # nil while an input is still pending.
  def self.call(check_run, rule_pack, pack)
    check = pack.checks[check_run.check_code]
    inputs = if check_run.document_type then document_inputs(check_run)
    elsif check&.derived? then derived_inputs(check_run, check, pack)
    else connector_inputs(check_run)
    end
    return unless inputs

    Result.new(rule_pack.evaluate(check_run.check_code, inputs), inputs, evidence(inputs))
  end

  # Tasks of one capability asked about several subjects merge into one input: the facts of all, and
  # the worst outcome, so a single subject a source could not answer leaves the input unanswered.
  def self.connector_inputs(check_run, allow_none: false)
    tasks = check_run.current_tasks.to_a
    return if (tasks.empty? && !allow_none) || tasks.any? { it.collected_at.nil? }

    by_capability = tasks.group_by(&:capability).sort.to_h do |capability, capability_tasks|
      outcomes = capability_tasks.map { it.trusted_result ? it.outcome : "invalid_result" }
      [ capability, { "outcome" => outcomes.min_by { WORST_FIRST.index(it) || 0 },
                      "facts" => capability_tasks.flat_map { |task| facts_about_subject(task).map { fact_json(it) } } } ]
    end
    { "kind" => "connector", "inputs" => by_capability }
  end

  # The derivation reads the documents the case's document checks evaluated for the check's types (so
  # an upload no check accepted is never read), waiting while one of those checks runs, and its
  # connector inputs. Its signals are captured with them, so a replay never runs it again.
  def self.derived_inputs(check_run, check, pack)
    connector = connector_inputs(check_run, allow_none: true) or return
    documents = evaluated_documents(check_run.submission, check.documents) or return
    context = Derivations::Context.new(submission: check_run.submission, documents:, inputs: connector["inputs"],
                                       params: check.params, policy: pack.policy(check_run.submission.policy_id))
    signals = Derivations.const_get(check.derivation.camelize).call(context)
    { "kind" => "derived", "documents" => documents.values.flatten.map { document_json(it) },
      "inputs" => connector["inputs"], "signals" => JSON.parse(signals.to_json) }
  end

  # The document versions the case's document checks accepted, per type; nil while one of those
  # checks has not settled.
  def self.evaluated_documents(submission, types)
    checks = submission.check_runs.where(check_code: types.map { CheckRun.document_code(it) }).index_by(&:document_type)
    return if checks.values.any? { it.state != "completed" }

    types.index_with do |type|
      ids = checks[type]&.evaluated_inputs&.fetch("documents", [])&.pluck("document_id").to_a
      ids.empty? ? [] : submission.documents.without_content.where(id: ids.map { Dossier::PublicId.parse(Document.public_id_prefix, it) }).order(:created_at, :id).to_a
    end
  end

  def self.document_inputs(check_run)
    documents = Document.current(check_run.submission, check_run.document_type)
    return unless documents.all?(&:settled?)

    { "kind" => "documents", "documents" => documents.map { document_json(it) } }
  end

  # How the rule pack judges one document on its own, as when it is the only upload of its type.
  def self.document_outcome(rule_pack, check_code, document)
    rule_pack.evaluate(check_code, { "kind" => "documents", "documents" => [ document_json(document) ] }).outcome
  end

  def self.facts_about_subject(task)
    task.facts.where(subject: Fact.subject_key(*task.identifiers.first)).order(:recorded_at, :id).to_a
  end

  def self.fact_json(fact)
    { "fact_id" => fact.id, "field" => fact.field, "value" => fact.value, "country_ext" => fact.country_ext,
      "source" => fact.source, "confidence" => fact.confidence.to_s, "observed_at" => fact.observed_at.utc.iso8601(6),
      "snapshot_sha256" => fact.snapshot_sha256 }
  end

  def self.document_json(document)
    { "document_id" => document.public_id, "sha256" => document.sha256, "status" => document.status,
      "warnings" => document.validation&.fetch("warnings")&.pluck("code").to_a,
      "findings" => document.extraction&.fetch("findings")&.pluck("code").to_a }
  end

  def self.evidence(inputs)
    documents = (inputs.fetch("documents", []) + inputs.fetch("signals", {}).fetch("supporting_documents", []))
                .map { it.slice("document_id", "sha256") }
    facts = inputs.fetch("inputs", {}).values.flat_map { it["facts"] }.map { it.slice("fact_id", "snapshot_sha256") }
    documents + facts
  end
  private_class_method :connector_inputs, :derived_inputs, :document_inputs, :facts_about_subject, :fact_json, :document_json,
                       :evidence
end
