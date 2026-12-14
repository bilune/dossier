module Api
  module V1
    # The printable verification report of a decided case, as HTML in the pack's language.
    class ReportsController < BaseController
      def show
        submission = Submission.lock("FOR SHARE").find_by_public_id!(params[:submission_id])
        return render_error(:conflict, "not_decided", "the submission is not decided") unless VerificationReport.available?(submission)

        render html: VerificationReport.render(submission, tenant_id: current_tenant.id)
      end
    end
  end
end
