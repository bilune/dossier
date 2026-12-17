# Everything a reviewer or a report needs about one case, read once inside the tenant scope: checks
# with the evidence they cite, the latest decision, the company as the tenant sees it, its current
# relationships and the timeline.
class CaseFile
  OWNERSHIP_DEPTH = 3

  attr_reader :submission

  def initialize(submission, tenant_id:)
    @submission = submission
    @tenant_id = tenant_id
  end

  def check_runs = @check_runs ||= submission.check_runs.order(:check_code).to_a

  def decision = @decision ||= submission.decisions.order(:created_at).last

  def history = @history ||= SubmissionHistorySerializer.call(submission)[:data]

  def entity
    return @entity if defined?(@entity)

    @entity = EntityProfile.find("ar.cuit:#{submission.tax_id}", type: "entity", tenant_id: @tenant_id)
  end

  def profile = @profile ||= entity && EntityProfile.for(entity, tenant_id: @tenant_id)

  def fields = @fields ||= profile ? profile.fields.index_by(&:field) : {}

  def company_name = fields["entity.legal_name"]&.value

  def graph = @graph ||= EntityRelationships.new(@tenant_id)

  def relationships = @relationships ||= entity ? graph.edges(entity, depth: OWNERSHIP_DEPTH) : []

  def signals(check_run) = check_run.evaluated_inputs&.fetch("signals", nil) || {}

  # The facts and documents a check cites, in the order it cites them; a reference that no longer
  # resolves (another tenant's row, say) is left out.
  def evidence(check_run)
    check_run.evidence_refs.filter_map do |ref|
      ref["fact_id"] ? cited_facts[ref["fact_id"]] : cited_documents[ref["document_id"]]
    end.uniq
  end

  def documents
    @documents ||= submission.documents.without_content.order(:created_at, :id).to_a
  end

  def document_type_of(fact) = fact.document_id && documents.find { it.id == fact.document_id }&.document_type

  private

  def cited_facts
    @cited_facts ||= begin
      ids = check_runs.flat_map(&:evidence_refs).filter_map { it["fact_id"] }.uniq
      Fact.visible_to(@tenant_id).where(id: ids).index_by(&:id)
    end
  end

  # A derived check can cite documents of other cases of the tenant (a corporate owner's register),
  # so references are resolved across the tenant scope, not only among this case's uploads.
  def cited_documents
    @cited_documents ||= begin
      ids = check_runs.flat_map(&:evidence_refs).filter_map { Dossier::PublicId.parse(Document.public_id_prefix, it["document_id"].to_s) }
      Document.without_content.where(id: ids.uniq).index_by(&:public_id)
    end
  end
end
