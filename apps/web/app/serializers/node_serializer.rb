# Query API views of nodes, their relationships and the facts behind them (c4.md §5.2).
module NodeSerializer
  def self.profile(profile)
    node = profile.node
    { id: node.primary_identifier, type: node.node_type,
      identifiers: profile.identifiers.map { { scheme: it.scheme, value: it.value } },
      fields: profile.fields.map { field(it, profile) } }
  end

  def self.field(field, profile)
    { field: field.field, value: field.value, conflict: field.conflict,
      values: field.values.map do |value|
        { value: value.value,
          sources: value.facts.map { { source: profile.source_of(it), observed_at: time(it.observed_at), fact_id: it.id } } }
      end }
  end

  def self.edge(edge, graph)
    relationship = edge.relationship
    { kind: relationship.kind, holder: { type: relationship.holder_type, id: edge.holder.primary_identifier, name: relationship.name },
      role: relationship.role, percentage: relationship.percentage&.to_f,
      indirect_percentage: (percentage(edge.indirect_share) if relationship.kind == "owner"),
      depth: edge.depth, path: edge.path, powers: relationship.powers, valid_from: relationship.valid_from&.iso8601,
      valid_to: relationship.valid_to&.iso8601, source: graph.source_of(relationship.fact), fact_id: relationship.fact_id,
      observed_at: time(relationship.observed_at) }
  end

  def self.role(entity, name, relationship, graph)
    { kind: relationship.kind, company: { id: entity.primary_identifier, name: },
      role: relationship.role, percentage: relationship.percentage&.to_f, powers: relationship.powers,
      valid_from: relationship.valid_from&.iso8601, valid_to: relationship.valid_to&.iso8601,
      source: graph.source_of(relationship.fact), fact_id: relationship.fact_id, observed_at: time(relationship.observed_at) }
  end

  def self.fact(fact, documents)
    document = documents[fact.document_id]
    { id: fact.id, subject: fact.subject, field: fact.field, value: fact.value, scope: fact.scope, source: fact.source,
      confidence: fact.confidence.to_f, observed_at: time(fact.observed_at), recorded_at: time(fact.recorded_at),
      snapshot_sha256: fact.snapshot_sha256,
      document: document && { id: document.public_id, document_type: document.document_type, span: fact.document_span } }
  end

  def self.percentage(share) = share && (share * 100).round(4).to_f

  def self.time(value) = value.utc.iso8601(6)
  private_class_method :field, :percentage, :time
end
