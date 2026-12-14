module Api
  module V1
    class SubmissionsController < BaseController
      include RequestContract

      idempotent :create, :run

      def create
        body, contract_errors = contract_body("SubmissionCreate")
        return if performed?

        submission = current_tenant.submissions.new(body.slice("country_code", "tax_id", "external_id"))
        return render_invalid(submission, contract_errors) if contract_errors.any? || !submission.save

        render json: SubmissionSerializer.call(submission), status: :created
      end

      def run
        submission = Submission.find_by_public_id!(params[:id])
        SubmissionRun.start!(submission)
        render json: SubmissionSerializer.call(submission), status: :accepted
      rescue SubmissionRun::InvalidStatus => error
        render_error(:conflict, "invalid_status", error.message)
      end

      def show
        render json: SubmissionSerializer.call(Submission.find_by_public_id!(params[:id]))
      end
    end
  end
end
