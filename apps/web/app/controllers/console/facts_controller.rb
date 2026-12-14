module Console
  # Click-to-source for one fact: a document fact opens its document at the cited span, a connector
  # fact shows the snapshot of the source's answer.
  class FactsController < BaseController
    UNSTORED = "unstored/".freeze

    def show
      @fact = Fact.visible_to(current_tenant.id).find(params[:id])
      if @fact.document_id
        document = Document.without_content.find(@fact.document_id)
        return redirect_to console_document_path(document.public_id, fact: @fact.id, anchor: "cited")
      end

      @snapshot = SourceSnapshot.find_by(sha256: @fact.snapshot_sha256) if @fact.snapshot_sha256
      @stored = @snapshot && !@snapshot.blob_key.start_with?(UNSTORED)
    end
  end
end
