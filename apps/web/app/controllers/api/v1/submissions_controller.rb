module Api
  module V1
    class SubmissionsController < BaseController
      include RequestContract

      idempotent :create

      def create
        body = contract_body("SubmissionCreate") or return
        submission = current_tenant.submissions.new(body.slice("country_code", "tax_id", "external_id"))
        return render_invalid(submission) unless submission.save

        render json: SubmissionSerializer.call(submission), status: :created
      end

      def show
        render json: SubmissionSerializer.call(Submission.find_by_public_id!(params[:id]))
      end
    end
  end
end
