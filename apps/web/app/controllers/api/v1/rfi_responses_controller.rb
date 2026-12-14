module Api
  module V1
    class RfiResponsesController < BaseController
      include RequestContract

      idempotent :create

      # Errors are rendered here rather than raised, so an idempotent retry replays them too.
      def create
        submission = Submission.find_by_public_id!(params[:submission_id])
        body, contract_errors = contract_body("RfiResponseCreate")
        return if performed?
        return render_error(:unprocessable_content, "invalid_request", "the request has invalid fields", fields: contract_errors) if contract_errors.any?

        unless SubmissionRun.answer_rfi!(submission, body.fetch("document_ids"))
          return render_error(:conflict, "rfi_expired", "the RFI expired; the submission moved to needs_review")
        end

        render json: SubmissionSerializer.call(submission.reload), status: :accepted
      rescue ActiveRecord::RecordNotFound
        render_error(:not_found, "not_found", "resource not found")
      rescue SubmissionRun::InvalidStatus => error
        render_error(:conflict, "invalid_status", error.message)
      rescue SubmissionRun::InvalidResponse => error
        render_error(:unprocessable_content, "invalid_request", error.message,
                     fields: [ { field: error.field, code: "invalid", message: error.message } ])
      end
    end
  end
end
