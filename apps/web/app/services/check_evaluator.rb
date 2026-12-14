# Evaluates a running check once its inputs are settled: the connector tasks of its current attempt,
# or the current documents of its type.
module CheckEvaluator
  CONNECTOR_CHECKS = {
    "business_existence" => BusinessExistence,
    "apocryphal_invoicer" => ApocryphalInvoicer,
    "registry_existence" => RegistryExistence,
    "credit_signal" => CreditSignal
  }.freeze

  Result = Data.define(:evaluation, :evidence_refs)

  # nil while an input is still pending.
  def self.call(check_run)
    check_run.document_type ? documents(check_run) : connector(check_run)
  end

  def self.connector(check_run)
    tasks = check_run.current_tasks.to_a
    return if tasks.empty? || tasks.any? { it.collected_at.nil? }

    inputs = tasks.to_h { [ it.capability, ConnectorInput.new(outcome: it.trusted_result ? it.outcome : "invalid_result", facts: facts_about_subject(it)) ] }
    evidence = inputs.values.flat_map(&:facts).map { { fact_id: it.id, snapshot_sha256: it.snapshot_sha256 } }
    Result.new(CONNECTOR_CHECKS.fetch(check_run.check_code).evaluate(inputs), evidence)
  end

  def self.documents(check_run)
    documents = Document.current(check_run.submission, check_run.document_type)
    return unless documents.all?(&:settled?)

    Result.new(DocumentCheck.evaluate(documents), documents.map { { document_id: it.public_id, sha256: it.sha256 } })
  end

  def self.facts_about_subject(task)
    task.facts.where(subject: Fact.subject_key(*task.identifiers.first)).order(:recorded_at, :id).to_a
  end
  private_class_method :connector, :documents, :facts_about_subject
end
