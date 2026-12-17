module Console
  class SubmissionsController < BaseController
    DEFAULT_STATUS = "needs_review".freeze
    PAGE_SIZE = 50

    def index
      @status = Submission::STATUSES.include?(params[:status]) ? params[:status] : DEFAULT_STATUS
      @counts = Submission.group(:status).count
      @pages = [ (@counts.fetch(@status, 0).to_f / PAGE_SIZE).ceil, 1 ].max
      @page = params[:page].to_s.match?(/\A\d+\z/) ? params[:page].to_i.clamp(1, @pages) : 1
      @submissions = Submission.where(status: @status).order(updated_at: :desc, id: :desc)
                               .offset((@page - 1) * PAGE_SIZE).limit(PAGE_SIZE)
    end

    # Under a share lock, so the status, checks and timeline come from one moment.
    def show
      submission = Submission.lock("FOR SHARE").find_by_public_id!(params[:id])
      @case = CaseFile.new(submission, tenant_id: current_tenant.id)
      @requestable = requestable_checks(submission)
      @case_version = Review.case_version(submission)
    end

    def report
      submission = Submission.lock("FOR SHARE").find_by_public_id!(params[:id])
      return redirect_to(console_submission_path(submission.public_id), alert: "The case is not decided.") unless VerificationReport.available?(submission)

      render html: VerificationReport.render(submission, tenant_id: current_tenant.id)
    end

    private

    # Checks the rule pack has an RFI message for, given their current reason.
    def requestable_checks(submission)
      return [] unless submission.status == Review::REVIEWABLE

      rule_pack = submission.pinned_pack.rule_pack
      @case.check_runs.select { it.state == "completed" && rule_pack.rfi_item(it.check_code, it.reason_code) }
    rescue Dossier::CountryPack::VersionMismatch
      []
    end
  end
end
