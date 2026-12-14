module Api
  module V1
    # The customer's own final decision on a case waiting for review (api-model.md), recorded as a
    # review from the API channel.
    class StatusesController < BaseController
      include RequestContract

      ACTIONS = Review::OUTCOMES.invert.freeze
      DEFAULT_REVIEWER = "api".freeze

      idempotent :update

      # Errors are rendered here rather than raised, so an idempotent retry replays them too.
      def update
        submission = Submission.find_by_public_id!(params[:submission_id])
        body, contract_errors = contract_body("SubmissionStatusUpdate")
        return if performed?
        return render_error(:unprocessable_content, "invalid_request", "the request has invalid fields", fields: contract_errors) if contract_errors.any?

        Review.record!(submission, action: ACTIONS.fetch(body.fetch("status")), reason: body.fetch("reason"),
                                   reviewer: body.fetch("reviewer", DEFAULT_REVIEWER), channel: "api")
        render json: SubmissionSerializer.call(submission)
      rescue ActiveRecord::RecordNotFound
        render_error(:not_found, "not_found", "resource not found")
      rescue Review::NotReviewable => error
        render_error(:conflict, "invalid_status", error.message)
      rescue Review::Invalid => error
        render_error(:unprocessable_content, "invalid_request", error.message)
      end
    end
  end
end
