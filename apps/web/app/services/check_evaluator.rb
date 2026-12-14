# Evaluates a running check once its inputs are settled: captures them as JSON (the connector tasks
# of its current attempt, or the current documents of its type) and hands that to the rule pack, so
# a recorded decision can be replayed from exactly what was evaluated.
module CheckEvaluator
  Result = Data.define(:evaluation, :inputs, :evidence_refs)

  # nil while an input is still pending.
  def self.call(check_run, rule_pack)
    inputs = check_run.document_type ? document_inputs(check_run) : connector_inputs(check_run)
    return unless inputs

    Result.new(rule_pack.evaluate(check_run.check_code, inputs), inputs, evidence(inputs))
  end

  def self.connector_inputs(check_run)
    tasks = check_run.current_tasks.to_a
    return if tasks.empty? || tasks.any? { it.collected_at.nil? }

    by_capability = tasks.sort_by(&:capability).to_h do |task|
      [ task.capability, { "outcome" => task.trusted_result ? task.outcome : "invalid_result",
                           "facts" => facts_about_subject(task).map { fact_json(it) } } ]
    end
    { "kind" => "connector", "inputs" => by_capability }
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
    if inputs["kind"] == "documents"
      inputs["documents"].map { it.slice("document_id", "sha256") }
    else
      inputs["inputs"].values.flat_map { it["facts"] }.map { it.slice("fact_id", "snapshot_sha256") }
    end
  end
  private_class_method :connector_inputs, :document_inputs, :facts_about_subject, :fact_json, :document_json, :evidence
end
