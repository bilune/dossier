# Turns the pinned policy and country pack into check runs and connector tasks (c4.md §4.1).
module CheckPlanner
  SUBJECTS = { "business.tax_id" => ->(submission) { [ "ar.cuit", submission.tax_id ] } }.freeze

  def self.plan!(submission, pack:, policy:)
    policy.checks.each do |code|
      check_run = create_check_run!(submission, code)
      dispatch!(check_run, pack.checks.fetch(code))
    end
    document_types(submission, policy).each { create_check_run!(submission, CheckRun.document_code(it)) }
  end

  # One task per input of the check's current attempt.
  def self.dispatch!(check_run, inputs = Legajo::CountryPack.for(check_run.submission.country_code).checks.fetch(check_run.check_code))
    submission = check_run.submission
    inputs.each do |input|
      ConnectorTask.dispatch!(check_run:, capability: input.capability, country: submission.country_code,
                              identifiers: [ SUBJECTS.fetch(input.subject).call(submission) ])
    end
  end

  # Required types always get a check, so a missing one fails; optional types only once uploaded.
  def self.document_types(submission, policy)
    policy.required_documents + (policy.optional_documents & submission.documents.distinct.pluck(:document_type))
  end

  def self.create_check_run!(submission, check_code)
    CheckRun.create!(tenant_id: submission.tenant_id, submission:, check_code:, state: "running")
  end
  private_class_method :create_check_run!
end
