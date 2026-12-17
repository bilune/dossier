# The people of a case and the company's name, as screening needs them (argentina.md §2.6): the acta's
# officers, the register's natural-person holders, the poder's attorneys, the derived and declared
# beneficial owners and the applicant, read from the documents the case accepted.
module CasePeople
  Person = Data.define(:name, :dni)

  # One entry per DNI and name: a person known under two names is screened under both, so a name the
  # customer typed never hides the one grounded in a document. A person without a matchable name
  # cannot be screened.
  def self.for(context, pack)
    people = candidates(context, pack).filter_map do |name, dni|
      Person.new(name: name.to_s.strip, dni: Derivations.dni(dni)) if Dossier::Names.tokens(name.to_s).any?
    end
    people.uniq { [ it.dni, Dossier::Names.normalize(it.name) ] }
  end

  # The legal name to screen: the constancia's when it is the company's, else the estatuto's.
  def self.entity_name(context)
    name = company_name(context) || Derivations.value(context.extracted("estatuto"), "legal_name")
    name if name.is_a?(String) && Dossier::Names.tokens(name).any?
  end

  # The legal name the constancia grounds next to the company's own CUIT: the only name bound to it.
  def self.company_name(context)
    constancia = context.extracted("constancia_inscripcion_arca")
    return unless Derivations.value(constancia, "cuit").to_s == context.submission.tax_id

    name = Derivations.value(constancia, "legal_name")
    name if name.is_a?(String) && Dossier::Names.tokens(name).any?
  end

  def self.candidates(context, pack)
    submission = context.submission
    [
      *rows(context, "acta_designacion_autoridades", "officers").map { [ it["name"], it["dni"] ] },
      *natural_holders(context),
      *rows(context, "poder", "attorneys").map { [ it["name"], it["dni"] ] },
      *beneficial_owners(context, pack).map { [ it["name"], it["dni"] ] },
      *Array(submission.declared_beneficial_owners).map { [ it["name"], it["dni"] ] },
      *([ [ submission.applicant["name"], submission.applicant["dni"] ] ] if submission.applicant)
    ]
  end

  # Holders identified by DNI, CUIL or a personal CUIT, whatever their share; one whose identifier
  # could not be read is still screened by name unless it is listed as a company.
  def self.natural_holders(context)
    register = context.extracted("registro_acciones") or return []
    rows = Derivations.list(register, "holders")
    rows.zip(Derivations::Ownership.register_holders(register)).filter_map do |row, holder|
      [ holder.name, holder.identifier ] if holder.person? || (holder.key.nil? && row["id_type"] != "cuit")
    end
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
  private_class_method :candidates, :natural_holders, :rows, :beneficial_owners
end
