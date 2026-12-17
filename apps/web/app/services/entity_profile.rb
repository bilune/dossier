# What a tenant can see about a company or person node (ADR 0003, c4.md §5.1): public facts plus
# its own, filtered here and again by row-level security inside a tenant scope. Per field it keeps the
# latest fact of each source (each document type counts as its own source); sources that disagree are
# a conflict, and every value is listed with its facts. Relationship facts are left to relationships.
class EntityProfile
  RELATIONSHIP_FIELDS = %w[entity.officer entity.owner entity.attorney person.role person.tax_id].freeze
  NAME_FIELDS = %w[entity.legal_name person.last_name person.first_name].freeze

  Value = Data.define(:value, :facts)
  Field = Data.define(:field, :value, :conflict, :values)

  attr_reader :node

  # `as_of` limits it to what was recorded by then.
  def self.for(node, tenant_id:, as_of: nil) = new(node, tenant_id, as_of)

  def initialize(node, tenant_id, as_of = nil)
    @node = node
    @tenant_id = tenant_id
    @as_of = as_of
  end

  def facts
    @facts ||= begin
      scope = Fact.visible_to(@tenant_id).where(subject: subjects)
      scope = scope.where(recorded_at: ..@as_of) if @as_of
      scope.order(:observed_at, :recorded_at, :id).to_a
    end
  end

  # A node by `<scheme>:<value>`, never created; nil when the identifier names nothing of that type
  # the tenant can see.
  def self.find(identifier, type:, tenant_id:)
    scheme, value = identifier.to_s.split(":", 2)
    key = EntityResolver.primary_key(scheme, value.to_s) or return
    node = (type == "entity" ? Entity : Person).find_by(primary_identifier: key) or return
    node if self.for(node, tenant_id:).visible?
  end

  # A person's CUIT names the same person as its CUIL.
  def subjects
    identifiers.flat_map { [ it.subject_key, (Fact.subject_key("ar.cuit", it.value) if it.scheme == "ar.cuil") ] }.compact.uniq
  end

  def identifiers = node.identifiers.visible_to(@tenant_id).order(:scheme, :value).uniq { [ it.scheme, it.value ] }

  # Whether the tenant can see anything about the node at all.
  def visible?
    Fact.visible_to(@tenant_id).exists?(subject: subjects) || Relationship.visible_to(@tenant_id)
                              .where(entity_id: node.id).or(Relationship.visible_to(@tenant_id).where(holder_id: node.id)).exists?
  end

  def fields
    descriptive = facts.reject { RELATIONSHIP_FIELDS.include?(it.field) }
    descriptive.group_by(&:field).sort.map { |field, field_facts| field(field, field_facts) }
  end

  def source_of(fact) = fact.document_id ? "document:#{document_types.fetch(fact.document_id)}" : fact.source

  private

  def field(name, field_facts)
    latest = field_facts.group_by { source_of(it) }.values.map(&:last).sort_by { [ it.observed_at, it.recorded_at ] }
    values = latest.group_by { comparable(name, it.value) }.values.map { Value.new(value: it.first.value, facts: it) }
    Field.new(field: name, value: latest.last.value, conflict: values.size > 1, values:)
  end

  def comparable(field, value) = NAME_FIELDS.include?(field) ? Dossier::Names.normalize(value) : value

  def document_types
    @document_types ||= Document.without_content.where(id: facts.filter_map(&:document_id).uniq).to_h { [ it.id, it.document_type ] }
  end
end
