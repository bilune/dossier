# Runs every five minutes as the database owner (config/recurring.yml): a case in processing or
# pending_rfi with nothing to wait on is a bug (ADR 0005). It is repaired; one found stuck again after a repair is
# reported at error level, the alert for a fault the repair does not fix.
class InvariantCheckJob < ApplicationJob
  def perform
    Submission.where(status: %w[processing pending_rfi]).ids.each { check(it) }
  end

  private

  def check(submission_id)
    Submission.transaction do
      submission = Submission.lock.find(submission_id)
      next unless SubmissionRun.stuck?(submission)

      recurring = submission.repaired_at.present?
      Rails.logger.public_send(recurring ? :error : :warn,
                               "#{recurring ? 'stuck_case_recurring' : 'stuck_case'} submission=#{submission.public_id}")
      SubmissionRun.repair!(submission)
      submission.update!(repaired_at: Time.current)
    end
  end
end
