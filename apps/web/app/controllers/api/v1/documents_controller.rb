module Api
  module V1
    class DocumentsController < BaseController
      idempotent :create

      ACCEPTING = %w[pending pending_rfi].freeze

      # Errors are rendered here rather than raised, so an idempotent retry replays them too. The
      # submission's row lock orders an upload against a concurrent run.
      def create
        submission = Submission.find_by_public_id!(params[:submission_id]).lock!
        return render_error(:unsupported_media_type, "unsupported_media_type", "send the body as application/pdf") unless request.media_type == "application/pdf"

        content = request.raw_post.b
        error = upload_error(content)
        return render_error(:unprocessable_content, "invalid_request", error[:message], fields: [ error ]) if error
        unless ACCEPTING.include?(submission.status)
          return render_error(:conflict, "invalid_status", "documents can be added only to a pending submission or one in pending_rfi")
        end

        document = submission.documents.create!(tenant_id: submission.tenant_id, document_type: params[:document_type],
                                                sha256: Digest::SHA256.hexdigest(content), byte_size: content.bytesize, content:)
        render json: DocumentSerializer.call(document), status: :created
      rescue ActiveRecord::RecordNotFound
        render_error(:not_found, "not_found", "resource not found")
      end

      private

      def idempotency_query = [ params[:document_type].to_s ]

      def upload_error(content)
        if Document::TYPES.exclude?(params[:document_type])
          { field: "document_type", code: "unsupported_document_type", message: "is not a supported document type" }
        elsif content.empty?
          { field: "body", code: "required", message: "is required" }
        elsif content.bytesize > Document::MAX_BYTES
          { field: "body", code: "too_large", message: "is larger than #{Document::MAX_BYTES} bytes" }
        end
      end
    end
  end
end
