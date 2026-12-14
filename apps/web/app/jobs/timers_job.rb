# Runs every second as the database owner (config/recurring.yml): fires the durable timers stored in
# rows (ADR 0005). Due re-checks start a new attempt; connector tasks nobody claimed past their
# deadline complete as unavailable, so a stopped worker cannot hold a case in processing; an RFI
# nobody answered in time expires and its case goes to an analyst.
class TimersJob < ApplicationJob
  BATCH_SIZE = 100
  # Past the deadline a worker would answer `deadline_exceeded` itself; the grace leaves it that turn.
  CLAIM_GRACE = 1.minute

  def perform
    fire_due_rechecks
    expire_due_rfis
    BATCH_SIZE.times { expire_next_overdue_task or break }
  end

  private

  # Ids first, then each case under its own lock (submission before check run, as everywhere).
  def fire_due_rechecks
    CheckRun.with_timer.where(next_run_at: ..Time.current).order(:next_run_at).limit(BATCH_SIZE)
            .pluck(:id, :submission_id).each do |id, submission_id|
      CheckRun.transaction do
        submission = Submission.lock.find(submission_id)
        check_run = submission.check_runs.find(id)
        SubmissionRun.recheck!(submission, check_run) if check_run.next_run_at&.<=(Time.current)
      end
    end
  end

  def expire_due_rfis
    Rfi.open.where(expires_at: ..Time.current).order(:expires_at).limit(BATCH_SIZE)
       .pluck(:id, :submission_id).each do |id, submission_id|
      Rfi.transaction do
        submission = Submission.lock.find(submission_id)
        rfi = submission.rfis.lock.find(id)
        next unless rfi.status == "open" && rfi.expires_at <= Time.current

        rfi.expire!
        submission.transition_to!("needs_review")
      end
    end
  end

  # The worker holds a claimed task's row lock until it completes it, so skipping locked rows never
  # expires a task a worker is running.
  def expire_next_overdue_task
    ConnectorTask.transaction do
      task = ConnectorTask.where(status: "pending").where(deadline_at: ...CLAIM_GRACE.ago)
                          .order(:deadline_at).lock("FOR UPDATE SKIP LOCKED").first
      task&.expire!
    end
  end
end
