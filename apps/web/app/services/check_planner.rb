# Turns the pinned policy and country pack into check runs and connector tasks (c4.md §4.1). A
# derived check reads documents, so it waits in pending until they settle and is started then.
module CheckPlanner
  # Each subject gives the identifier lists to ask about, one task each: none when it is unknown.
  SUBJECTS = {
    "business.tax_id" => ->(submission, _pack) { [ [ [ "ar.cuit", submission.tax_id ] ] ] },
    "applicant.dni" => lambda { |submission, _pack|
      dni = Derivations.dni(submission.applicant&.dig("dni"))
      dni ? [ [ [ "ar.dni", dni ] ] ] : []
    },
    "case.entity_name" => lambda { |submission, _pack|
      name = CasePeople.entity_name(CasePeople.context(submission))
      name ? [ [ [ "entity.name", name ] ] ] : []
    },
    "case.people" => ->(submission, pack) { CasePeople.for(submission, pack).map { [ [ "person.name", it.name ] ] } },
    "case.people_with_dni" => lambda { |submission, pack|
      CasePeople.for(submission, pack).map { [ [ "person.name", it.name ], *([ [ "ar.dni", it.dni ] ] if it.dni) ] }
    }
  }.freeze

  def self.plan!(submission, pack:, policy:)
    policy.checks.each do |code|
      check = pack.checks.fetch(code)
      if check.documents.any?
        create_check_run!(submission, code, state: "pending")
      else
        dispatch!(create_check_run!(submission, code, inputs: resolve_inputs(submission, check, pack)))
      end
    end
    document_types(submission, policy).each { create_check_run!(submission, CheckRun.document_code(it)) }
  end

  # Starts a pending derived check once none of its document types has a pending upload; false while
  # it still waits.
  def self.start_when_ready!(check_run, pack)
    check = pack.checks.fetch(check_run.check_code)
    return false if check_run.submission.documents.pending.exists?(document_type: check.documents)

    check_run.start!(inputs: resolve_inputs(check_run.submission, check, pack))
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

  def self.resolve_inputs(submission, check, pack)
    check.inputs.flat_map do |input|
      SUBJECTS.fetch(input.subject).call(submission, pack).map { { capability: input.capability, identifiers: it } }
    end
  end

  def self.create_check_run!(submission, check_code, inputs: [], state: "running")
    CheckRun.create!(tenant_id: submission.tenant_id, submission:, check_code:, inputs:, state:)
  end
  private_class_method :resolve_inputs, :create_check_run!
end
