# The current officers, owners and attorneys of a company as a tenant sees them (c4.md §5.2): per
# kind, the latest listing of each source (one document, or one connector answer), so a replaced acta
# or register no longer counts. Corporate owners are followed up to a depth, multiplying shares.
class EntityRelationships
  MAX_DEPTH = 8

  Edge = Data.define(:relationship, :holder, :depth, :path, :indirect_share)

  def initialize(tenant_id)
    @tenant_id = tenant_id
    @current = {}
    @holders = {}
    @document_types = {}
  end

  def edges(entity, kind: nil, depth: 1)
    rows = current(entity).select { kind.nil? || it.kind == kind }
    direct = rows.map { edge(it, 1, [ entity.primary_identifier ], share(it)) }
    direct + direct.select { it.relationship.kind == "owner" }.flat_map { indirect(it, depth.clamp(1, MAX_DEPTH)) }
  end

  # The current rows of every kind of the company. The latest listing is chosen among all the facts
  # of its subject, field and source, edges or not: a newer register whose holders could not be
  # resolved still replaces the older one, and an IGJ answer about one person only replaces that
  # person's earlier answer.
  def current(entity)
    @current[entity.id] ||= begin
      rows = Relationship.visible_to(@tenant_id).where(entity:).includes(:fact).to_a
      latest = latest_fact_ids(rows.map(&:fact))
      rows.select { latest.include?(it.fact_id) }
          .uniq { [ it.kind, it.holder_type, it.holder_id, it.role, it.percentage, source_of(it.fact) ] }
    end
  end

  def holder(relationship)
    @holders[[ relationship.holder_type, relationship.holder_id ]] ||= relationship.holder
  end

  # Each document type counts as its own source, as in EntityProfile.
  def source_of(fact) = fact.document_id ? "document:#{@document_types.fetch(fact.document_id)}" : fact.source

  private

  def remember_document_types(facts)
    ids = facts.filter_map(&:document_id).uniq - @document_types.keys
    @document_types.merge!(Document.without_content.where(id: ids).pluck(:id, :document_type).to_h) if ids.any?
  end

  def latest_fact_ids(facts)
    remember_document_types(facts)
    keys = facts.map { [ it.subject, it.field, source_of(it) ] }.uniq
    keys.flat_map do |subject, field, source|
      candidates = Fact.visible_to(@tenant_id).where(subject:, field:).to_a
      remember_document_types(candidates)
      listings = candidates.select { source_of(it) == source }.group_by { listing_of(it) }.values
      listings.max_by { |listing| [ listing.map(&:observed_at).max, listing.map(&:recorded_at).max ] }.map(&:id)
    end.to_set
  end

  # The facts recorded together: one document, or one connector answer (its task; a snapshot can back
  # many answers).
  def listing_of(fact) = fact.document_id || fact.connector_task_id || fact.snapshot_sha256 || fact.id

  def edge(relationship, depth, path, indirect_share)
    Edge.new(relationship:, holder: holder(relationship), depth:, path:, indirect_share:)
  end

  def share(relationship) = relationship.percentage && Rational(relationship.percentage.to_s) / 100

  # A cycle stops the path; an owner without a percentage makes every share below it unknown.
  def indirect(parent, depth)
    owner = parent.holder
    return [] if parent.depth >= depth || parent.relationship.holder_type != "entity" || parent.path.include?(owner.primary_identifier)

    path = parent.path + [ owner.primary_identifier ]
    current(owner).select { it.kind == "owner" }.flat_map do |row|
      child_share = parent.indirect_share && share(row) && parent.indirect_share * share(row)
      child = edge(row, parent.depth + 1, path, child_share)
      [ child, *indirect(child, depth) ]
    end
  end
end
