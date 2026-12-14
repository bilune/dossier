module Console
  # A document with its extracted fields; the cited page's text comes from the document pipeline,
  # whose text extraction the spans are measured on.
  class DocumentsController < BaseController
    def show
      @document = Document.find_by_public_id!(params[:id])
      @page = params[:page].to_i if params[:page].to_s.match?(/\A\d+\z/)
      @span = span_param
      @fact = Fact.visible_to(current_tenant.id).find_by(id: params[:fact]) if params[:fact].to_s.match?(/\A\h{8}-\h{4}-\h{4}-\h{4}-\h{12}\z/)
      @pages = DocpipeClient.page_texts(@document) if @document.extraction
    end

    def file
      document = Document.find_by_public_id!(params[:id])
      send_data document.content, type: "application/pdf", disposition: "inline", filename: "#{document.public_id}.pdf"
    end

    private

    def span_param
      start, finish = params.values_at(:start, :end).map { it.to_s.match?(/\A\d+\z/) ? it.to_i : nil }
      start...finish if start && finish && finish > start
    end
  end
end
