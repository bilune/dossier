# What a tenant can see about a company or person node (ADR 0003, c4.md §5.1): public facts plus
# its own, filtered here and again by row-level security inside a tenant scope. Per field it keeps the
# latest fact of each source (each document type counts as its own source); sources that disagree are
# a conflict, and every value is listed with its facts. Relationship facts are left to relationships.
class EntityProfile
  RELATIONSHIP_FIELDS = %w[entity.officer entity.owner entity.attorney person.role person.tax_id].freeze
  NAME_FIELDS = %w[entity.legal_name person.last_name person.first_name].freeze

  Value = Data.define(:value, :facts)
  Field = Data.define(:field, :value, :conflict, :values)

  attr_reader :node, :facts

  def self.for(node, tenant_id:) = new(node, tenant_id)

  def initialize(node, tenant_id)
    @node = node
    @tenant_id = tenant_id
    @facts = Fact.visible_to(tenant_id).where(subject: subjects).order(:observed_at, :recorded_at, :id).to_a
  end

  # Every identifier locates facts, whose own scope decides what is read. A person's CUIT names the
  # same person as its CUIL.
  def subjects
    node.identifiers.flat_map { [ it.subject_key, (Fact.subject_key("ar.cuit", it.value) if it.scheme == "ar.cuil") ] }.compact.uniq
  end

  def identifiers = node.identifiers.visible_to(@tenant_id).order(:scheme, :value).uniq { [ it.scheme, it.value ] }

  # Whether the tenant can see anything about the node at all.
  def visible?
    facts.any? || Relationship.visible_to(@tenant_id)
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

  def comparable(field, value) = NAME_FIELDS.include?(field) ? Legajo::Names.normalize(value) : value

  def document_types
    @document_types ||= Document.without_content.where(id: facts.filter_map(&:document_id).uniq).to_h { [ it.id, it.document_type ] }
  end
end
