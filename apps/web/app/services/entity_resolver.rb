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

  # The node an identifier names, without creating it; nil for schemes that name no node (names) or
  # malformed values.
  def self.find(scheme, value)
    key = primary_key(scheme, value.to_s) or return
    (key.start_with?("ar.cuit:") ? Entity : Person).find_by(primary_identifier: key)
  end

  # Companies are keyed on the CUIT, people on the DNI, which a CUIL (or a person's CUIT) embeds in
  # digits 3 to 10.
  def self.primary_key(scheme, value)
    case scheme
    when "ar.dni" then "ar.dni:#{value.to_i}" if value.match?(DNI)
    when "ar.cuil", "ar.cuit"
      return unless Legajo::Cuit.error(value).nil?
      return "ar.cuit:#{value}" unless PERSON_CUIT_PREFIXES.include?(value[0, 2])

      embedded = value[2, 8].to_i.to_s
      "ar.dni:#{embedded}" if embedded.match?(DNI)
    end
  end

  def self.resolve_fact!(fact)
    node = node!(*fact.scheme_and_value, fact) or return
    value = fact.value

    case [ node.node_type, fact.field, value ]
    in [ "entity", "entity.officer", Hash ]
      number = value["dni"] || (value["document_number"] if value["document_type"] == "DNI")
      party!(fact, node, "officer", person!(number, fact), role: text(value["role"]), valid_from: date(value["mandate_start"]),
                                                           valid_to: date(value["mandate_end"]))
    in [ "entity", "entity.owner", Hash ]
      party!(fact, node, "owner", owner!(value, fact), percentage: (value["percentage"] if value["percentage"].is_a?(Numeric)))
    in [ "entity", "entity.attorney", Hash ]
      powers = value["powers"].is_a?(Array) ? value["powers"].grep(String) : []
      party!(fact, node, "attorney", person!(value["dni"], fact), powers:, valid_from: date(value["granted_on"]),
                                                                  valid_to: date(value["valid_until"]))
    in [ "person", "person.role", Hash ]
      company = node!("ar.cuit", value["company_cuit"].to_s, fact)
      roles = value["roles"].is_a?(Array) ? value["roles"].grep(String) : []
      roles.each { relate!(fact, company, "officer", node, role: it) } if company.is_a?(Entity)
    in [ "person", "person.tax_id", String ]
      node!("ar.cuil", value, fact) if primary_key("ar.cuil", value) == node.primary_identifier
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
    Relationship.create!(kind:, entity:, holder_type: holder.node_type, holder_id: holder.id, name: text(fact.value["name"]),
                         fact:, scope: fact.scope, tenant_id: fact.tenant_id, source: fact.source,
                         observed_at: fact.observed_at, **attributes)
  end

  # A person already related to the company, in a scope the fact's owner can see, whose name matches.
  def self.propose!(fact, entity, kind)
    name = text(fact.value["name"]).presence or return
    related = Relationship.visible_to(fact.tenant_id).where(entity:, holder_type: "person").where.not(name: nil)
    scores = related.group_by(&:holder_id).transform_values { |rows| rows.map { Legajo::Names.score(name, it.name) }.max }
    scores.select { |_, score| score >= Legajo::Names::CONTAINED }.each do |person_id, score|
      ResolutionProposal.create!(kind:, entity:, person_id:, name:, score:, fact:, scope: fact.scope, tenant_id: fact.tenant_id)
    end
  end

  def self.owner!(value, fact)
    case value["id_type"]
    when "dni" then person!(value["id"], fact)
    when "cuit", "cuil" then node!("ar.#{value['id_type']}", value["id"].to_s, fact)
    end
  end

  def self.person!(dni, fact) = (node!("ar.dni", dni, fact) if dni.is_a?(String) && dni.match?(DNI))

  # Finds or creates the node and records the identifier in the fact's scope. Inserts skip conflicts
  # instead of raising them, so concurrent jobs agree and no duplicate-key error (which the database
  # would log with the key) is ever raised; values travel as named binds, filtered from the SQL log.
  def self.node!(scheme, value, fact)
    key = primary_key(scheme, value) or return
    model = key.start_with?("ar.cuit:") ? Entity : Person
    insert!("INSERT INTO #{model.table_name} (country, primary_identifier, created_at) VALUES ($1, $2, now()) " \
            "ON CONFLICT (primary_identifier) DO NOTHING", country: COUNTRY, primary_identifier: key)
    node = model.find_by!(primary_identifier: key)
    identifier_scheme = scheme == "ar.cuit" && model == Person ? "ar.cuil" : scheme
    insert!("INSERT INTO identifiers (subject_type, subject_id, scheme, value, scope, tenant_id, created_at) " \
            "VALUES ($1, $2, $3, $4, $5, $6, now()) ON CONFLICT (scheme, value, scope, tenant_id) DO NOTHING",
            subject_type: node.node_type, subject_id: node.id, scheme: identifier_scheme,
            value: identifier_scheme == "ar.dni" ? value.to_i.to_s : value, scope: fact.scope, tenant_id: fact.tenant_id)
    node
  end

  def self.insert!(sql, **values)
    binds = values.map { |name, value| ActiveRecord::Relation::QueryAttribute.new(name.to_s, value, ActiveRecord::Type::Value.new) }
    ActiveRecord::Base.connection.exec_query(sql, "EntityResolver", binds)
  end

  def self.text(value) = (value if value.is_a?(String))

  def self.date(value)
    Date.iso8601(value) if value.is_a?(String)
  rescue Date::Error
    nil
  end
  private_class_method :resolve_fact!, :party!, :relate!, :propose!, :owner!, :person!, :node!, :insert!, :text, :date
end
