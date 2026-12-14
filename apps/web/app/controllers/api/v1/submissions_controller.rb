module Api
  module V1
    class SubmissionsController < BaseController
      idempotent :create

      def create
        submission = current_tenant.submissions.new(submission_params)
        return render_invalid(submission) unless submission.save

        render json: SubmissionSerializer.call(submission), status: :created
      end

      def show
        render json: SubmissionSerializer.call(Submission.find_by_public_id!(params[:id]))
      end

      private

      def submission_params
        params.slice(:country_code, :tax_id, :external_id).permit(:country_code, :tax_id, :external_id)
      end
    end
  end
end
