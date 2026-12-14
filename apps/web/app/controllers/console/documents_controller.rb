module Console
  # A document with its extracted fields; the cited page's text comes from the document pipeline,
  # whose text extraction the spans are measured on. A cited fact fixes the page and span to the ones
  # it was read from; without one, any field's span can be shown.
  class DocumentsController < BaseController
    UUID = /\A\h{8}-\h{4}-\h{4}-\h{4}-\h{12}\z/
    NUMBER = /\A\d+\z/

    def show
      @document = Document.without_content.find_by_public_id!(params[:id])
      @fact = Fact.visible_to(current_tenant.id).find_by(id: params[:fact], document_id: @document.id) if params[:fact].to_s.match?(UUID)
      @page, @span = @fact ? cited(@fact) : requested
      @pages = DocpipeClient.page_texts(Document.find(@document.id)) if @page && @document.extraction
    end

    def file
      document = Document.find_by_public_id!(params[:id])
      send_data document.content, type: "application/pdf", disposition: "inline", filename: "#{document.public_id}.pdf"
    end

    private

    def cited(fact)
      span = Console::FactsController.first_span(fact.document_span)
      [ span["page"], span["start"] && span["end"] && span["end"] > span["start"] ? span["start"]...span["end"] : nil ]
    end

    def requested
      page, start, finish = params.values_at(:page, :start, :end).map { it.to_s.match?(NUMBER) ? it.to_i : nil }
      [ page&.positive? ? page : nil, start && finish && finish > start ? start...finish : nil ]
    end
  end
end
