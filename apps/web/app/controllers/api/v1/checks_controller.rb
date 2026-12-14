module Api
  module V1
    class ChecksController < BaseController
      def index
        submission = Submission.find_by_public_id!(params[:submission_id])
        render json: { data: submission.check_runs.order(:check_code).map { CheckRunSerializer.call(it) } }
      end
    end
  end
end
