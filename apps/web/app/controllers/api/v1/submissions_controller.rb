module Api
  module V1
    class SubmissionsController < BaseController
      include RequestContract

      idempotent :create, :run

      def create
        body, contract_errors = contract_body("SubmissionCreate")
        return if performed?

        submission = current_tenant.submissions.new(body.slice(*Submission::INTAKE_FIELDS))
        return render_invalid(submission, contract_errors) if contract_errors.any? || !submission.save

        render json: SubmissionSerializer.call(submission), status: :created
      end

      # Errors are rendered here rather than raised, so an idempotent retry replays them too.
      def run
        submission = Submission.find_by_public_id!(params[:id])
        SubmissionRun.start!(submission, auto_approve_enabled: current_tenant.auto_approve_enabled)
        render json: SubmissionSerializer.call(submission), status: :accepted
      rescue ActiveRecord::RecordNotFound
        render_error(:not_found, "not_found", "resource not found")
      rescue SubmissionRun::InvalidStatus => error
        render_error(:conflict, "invalid_status", error.message)
      rescue SubmissionRun::InvalidPolicy => error
        render_error(:unprocessable_content, "invalid_request", "the request has invalid fields",
                     fields: [ { field: "policy_id", code: error.code, message: error.message } ])
      end

      # Under the same share lock as show, so no transition commits between the timeline's reads.
      def history
        render json: SubmissionHistorySerializer.call(Submission.lock("FOR SHARE").find_by_public_id!(params[:id]))
      end

      # The share lock waits for a transition in flight, so the status and the open RFI agree.
      def show
        render json: SubmissionSerializer.call(Submission.lock("FOR SHARE").find_by_public_id!(params[:id]))
      end
    end
  end
end
