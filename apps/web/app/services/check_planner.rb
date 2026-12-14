# Turns the pinned policy and country pack into check runs and connector tasks (c4.md §4.1). A
# derived check reads documents, so it waits in pending until they settle and is started then.
module CheckPlanner
  # What a subject is resolved against: for a derived check, the documents its document checks accepted.
  Scope = Data.define(:submission, :pack, :check, :documents) do
    def context = Derivations::Context.new(submission:, documents:, inputs: {}, params: check.params, policy: nil)
  end

  # Each subject gives the identifier lists to ask about, one task each: none when it is unknown.
  SUBJECTS = {
    "business.tax_id" => ->(scope) { [ [ [ "ar.cuit", scope.submission.tax_id ] ] ] },
    # Asked only when IGJ must corroborate the applicant as an officer, so an IGJ outage leaves alone
    # the cases that do not need it.
    "applicant.igj_officer" => lambda { |scope|
      dni = Derivations.dni(scope.submission.applicant&.dig("dni"))
      dni && Derivations::ApplicantAuthorization.needs_registry?(scope.context, dni) ? [ [ [ "ar.dni", dni ] ] ] : []
    },
    "case.entity_name" => lambda { |scope|
      name = CasePeople.entity_name(scope.context)
      name ? [ [ [ "entity.name", name ] ] ] : []
    },
    "case.people" => ->(scope) { CasePeople.for(scope.context, scope.pack).map { [ [ "person.name", it.name ] ] } },
    "case.people_with_dni" => lambda { |scope|
      CasePeople.for(scope.context, scope.pack).map { [ [ "person.name", it.name ], *([ [ "ar.dni", it.dni ] ] if it.dni) ] }
    }
  }.freeze

  def self.plan!(submission, pack:, policy:)
    policy.checks.each do |code|
      check = pack.checks.fetch(code)
      if check.documents.any?
        create_check_run!(submission, code, state: "pending")
      else
        dispatch!(create_check_run!(submission, code, inputs: resolve_inputs(Scope.new(submission:, pack:, check:, documents: {}))))
      end
    end
    document_types(submission, policy).each { create_check_run!(submission, CheckRun.document_code(it)) }
  end

  # Starts a pending derived check once none of its document types has a pending upload and their
  # document checks have settled; false while it still waits.
  def self.start_when_ready!(check_run, pack)
    check = pack.checks.fetch(check_run.check_code)
    submission = check_run.submission
    return false if submission.documents.pending.exists?(document_type: check.documents)

    documents = CheckEvaluator.evaluated_documents(submission, check.documents) or return false
    check_run.start!(inputs: resolve_inputs(Scope.new(submission:, pack:, check:, documents:)))
    dispatch!(check_run)
    true
  end

  # One task per planned input, for the check's current attempt.
  def self.dispatch!(check_run)
    check_run.inputs.each do |input|
      ConnectorTask.dispatch!(check_run:, capability: input.fetch("capability"), country: check_run.submission.country_code,
                              identifiers: input.fetch("identifiers"))
    end
  end

  # Required types always get a check, so a missing one fails; optional types only once uploaded.
  def self.document_types(submission, policy)
    policy.required_documents + (policy.optional_documents & submission.documents.distinct.pluck(:document_type))
  end

  # Two subjects can resolve to the same question (two people with one name): it is asked once.
  def self.resolve_inputs(scope)
    scope.check.inputs.flat_map do |input|
      SUBJECTS.fetch(input.subject).call(scope).map { { capability: input.capability, identifiers: it } }
    end.uniq
  end

  def self.create_check_run!(submission, check_code, inputs: [], state: "running")
    CheckRun.create!(tenant_id: submission.tenant_id, submission:, check_code:, inputs:, state:)
  end
  private_class_method :resolve_inputs, :create_check_run!
end
