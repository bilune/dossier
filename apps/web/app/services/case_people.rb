# The people of a case and the company's name, as screening needs them (argentina.md §2.6): the
# applicant, the acta's officers, the register's natural-person holders, the poder's attorneys and
# the declared and derived beneficial owners, read from the case's current documents.
module CasePeople
  Person = Data.define(:name, :dni)

  DOCUMENT_TYPES = %w[constancia_inscripcion_arca estatuto acta_designacion_autoridades registro_acciones poder].freeze

  # Merged by DNI, else by normalized name; a person without a matchable name cannot be screened.
  def self.for(submission, pack)
    context = context(submission)
    people = candidates(context, pack).filter_map do |name, dni|
      Person.new(name: name.to_s.strip, dni: Derivations.dni(dni)) if Legajo::Names.tokens(name.to_s).any?
    end
    people.group_by { it.dni || "name:#{Legajo::Names.normalize(it.name)}" }.values.map(&:first)
  end

  def self.context(submission)
    documents = DOCUMENT_TYPES.index_with { Document.current(submission, it) }
    Derivations::Context.new(submission:, documents:, inputs: {}, params: {}, policy: nil)
  end

  # The legal name grounded in the constancia, else in the estatuto.
  def self.entity_name(context)
    %w[constancia_inscripcion_arca estatuto].each do |type|
      name = Derivations.value(context.extracted(type), "legal_name")
      return name if name.is_a?(String) && Legajo::Names.tokens(name).any?
    end
    nil
  end

  def self.candidates(context, pack)
    applicant = context.submission.applicant
    [
      *([ [ applicant["name"], applicant["dni"] ] ] if applicant),
      *rows(context, "acta_designacion_autoridades", "officers").map { [ it["name"], it["dni"] ] },
      *rows(context, "registro_acciones", "holders").select { it["id_type"] == "dni" }.map { [ it["name"], it["id"] ] },
      *rows(context, "poder", "attorneys").map { [ it["name"], it["dni"] ] },
      *Array(context.submission.declared_beneficial_owners).map { [ it["name"], it["dni"] ] },
      *beneficial_owners(context, pack).map { [ it["name"], it["dni"] ] }
    ]
  end

  def self.rows(context, type, list)
    document = context.extracted(type)
    document ? Derivations.list(document, list) : []
  end

  def self.beneficial_owners(context, pack)
    check = pack.checks["ownership"] or return []
    ownership = context.with(params: check.params, policy: pack.policy(context.submission.policy_id))
    Derivations::Ownership.call(ownership)["beneficial_owners"]
  end
  private_class_method :candidates, :rows, :beneficial_owners
end
