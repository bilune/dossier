# Resolves facts into company and person nodes on identifiers, and officer, owner and attorney facts
# into scoped relationships (c4.md §5.1, argentina.md §2.4). Names never merge nodes: a party named
# without an identifier gets proposals instead. Runs in the transaction that records the facts.
module EntityResolver
  COUNTRY = "ar".freeze
  PERSON_CUIT_PREFIXES = %w[20 23 24 27].freeze
  DNI = /\A\d{7,8}\z/

  def self.resolve!(facts)
    facts.each { resolve_fact!(it) }
  end

  # The node an identifier names, created on first sight; nil for schemes that name no node (names)
  # or malformed values.
  def self.node_for(scheme, value)
    value = value.to_s
    case scheme
    when "ar.dni" then person(value)
    when "ar.cuil" then person_of_cuil(value)
    when "ar.cuit" then PERSON_CUIT_PREFIXES.include?(value[0, 2]) ? person_of_cuil(value) : entity(value)
    end
  end

  def self.resolve_fact!(fact)
    node = node_for(*fact.scheme_and_value) or return

    case [ node.node_type, fact.field ]
    in [ "entity", "entity.officer" ]
      party!(fact, node, "officer", dni(fact.value["document_number"] || fact.value["dni"]),
             role: fact.value["role"], valid_from: date(fact.value["mandate_start"]), valid_to: date(fact.value["mandate_end"]))
    in [ "entity", "entity.owner" ]
      party!(fact, node, "owner", owner_node(fact.value), percentage: fact.value["percentage"])
    in [ "entity", "entity.attorney" ]
      party!(fact, node, "attorney", dni(fact.value["dni"]), powers: Array(fact.value["powers"]),
                                                              valid_from: date(fact.value["granted_on"]), valid_to: date(fact.value["valid_until"]))
    in [ "person", "person.role" ]
      company = node_for("ar.cuit", fact.value["company_cuit"])
      Array(fact.value["roles"]).each { relate!(fact, company, "officer", node, role: it) } if company.is_a?(Entity)
    in [ "person", "person.tax_id" ]
      person_of_cuil(fact.value.to_s, dni: node.primary_identifier.delete_prefix("ar.dni:"))
    else
      nil
    end
  end

  def self.party!(fact, entity, kind, holder, **attributes)
    if holder
      relate!(fact, entity, kind, holder, **attributes)
    else
      propose!(fact, entity, kind)
    end
  end

  def self.relate!(fact, entity, kind, holder, **attributes)
    Relationship.create!(kind:, entity:, holder_type: holder.node_type, holder_id: holder.id, name: fact.value["name"],
                         fact:, scope: fact.scope, tenant_id: fact.tenant_id, source: fact.source,
                         observed_at: fact.observed_at, **attributes)
  end

  # A person already related to the company, in a scope the fact's owner can see, whose name matches.
  def self.propose!(fact, entity, kind)
    name = fact.value["name"].presence or return
    related = Relationship.visible_to(fact.tenant_id).where(entity:, holder_type: "person").where.not(name: nil)
    scores = related.group_by(&:holder_id).transform_values { |rows| rows.map { Legajo::Names.score(name, it.name) }.max }
    scores.select { |_, score| score >= Legajo::Names::CONTAINED }.each do |person_id, score|
      ResolutionProposal.create!(kind:, entity:, person_id:, name:, score:, fact:, scope: fact.scope, tenant_id: fact.tenant_id,
                                 created_at: Time.current)
    end
  end

  def self.owner_node(value)
    id = value["id"].to_s
    case value["id_type"]
    when "dni" then dni(id)
    when "cuit", "cuil" then node_for(value["id_type"] == "cuil" ? "ar.cuil" : "ar.cuit", id)
    end
  end

  def self.dni(value) = (person(value.to_s) if value.to_s.match?(DNI))

  def self.person(value)
    return unless value.match?(DNI)

    node!(Person, "ar.dni", value.to_i.to_s)
  end

  # A CUIL (or a person's CUIT) embeds the DNI in digits 3 to 10. With `dni:` it must be that DNI.
  def self.person_of_cuil(value, dni: nil)
    return unless Legajo::Cuit.error(value).nil? && PERSON_CUIT_PREFIXES.include?(value[0, 2])

    embedded = value[2, 8].to_i.to_s
    return if dni && dni != embedded

    person = person(embedded)
    identify!(person, "ar.cuil", value)
    person
  end

  def self.entity(value)
    return unless Legajo::Cuit.error(value).nil?

    node!(Entity, "ar.cuit", value)
  end

  # Concurrent jobs may resolve the same identifier: the unique indexes keep one row and the loser
  # reads it back. Bound parameters keep the identifiers out of the SQL log.
  def self.node!(model, scheme, value)
    node = model.create_or_find_by!(primary_identifier: Fact.subject_key(scheme, value)) { it.country = COUNTRY }
    node.tap { identify!(it, scheme, value) }
  end

  def self.identify!(node, scheme, value)
    Identifier.create_or_find_by!(scheme:, value:) do |identifier|
      identifier.subject_type = node.node_type
      identifier.subject_id = node.id
    end
  end

  def self.date(value)
    Date.iso8601(value.to_s)
  rescue Date::Error
    nil
  end
  private_class_method :resolve_fact!, :party!, :relate!, :propose!, :owner_node, :dni, :person, :person_of_cuil, :entity,
                       :node!, :identify!, :date
end
