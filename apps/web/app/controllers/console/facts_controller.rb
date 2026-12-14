module Console
  # Click-to-source for one fact: a document fact opens its document at the cited span, a connector
  # fact shows the snapshot of the source's answer.
  class FactsController < BaseController
    def show
      @fact = Fact.visible_to(current_tenant.id).find(params[:id])
      if @fact.document_id
        document = Document.without_content.find(@fact.document_id)
        return redirect_to console_document_path(document.public_id, **span_params(@fact))
      end

      @snapshot = SourceSnapshot.find_by(sha256: @fact.snapshot_sha256) if @fact.snapshot_sha256
    end

    private

    # A fact read from a list of a document carries one span per item field; the first one is cited.
    def span_params(fact)
      span = fact.document_span.to_h
      span = span.values.flatten.find { it.is_a?(Hash) && it["page"] } || {} unless span["page"]
      { page: span["page"], start: span["start"], end: span["end"], fact: fact.id }.compact
    end
  end
end
