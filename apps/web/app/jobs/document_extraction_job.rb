# Runs every second as the database owner (config/recurring.yml): sends each pending document to the
# document pipeline and applies the answer. The call runs outside any transaction; the claim pushes
# the document's next attempt past the call's timeout, so a crash mid-call only delays it.
class DocumentExtractionJob < ApplicationJob
  BATCH_SIZE = 10
  MAX_ATTEMPTS = 5
  BASE_DELAY = 2.minutes

  def perform
    BATCH_SIZE.times { extract_next or break }
  end

  private

  def extract_next
    document = claim or return false
    answer = Legajo::Tracing.tracer.in_span("document.extract", attributes: { "legajo.document_type" => document.document_type }) do
      DocpipeClient.extract(document)
    end
    apply(document.id, answer)
    true
  end

  def claim
    Document.transaction do
      document = Document.pending.where("next_attempt_at IS NULL OR next_attempt_at <= ?", Time.current)
                         .order(:created_at).lock("FOR UPDATE SKIP LOCKED").first
      document&.tap { it.update!(attempts: it.attempts + 1, next_attempt_at: (BASE_DELAY * (2**it.attempts)).from_now) }
    end
  end

  def apply(document_id, answer)
    Document.transaction do
      document = Document.find(document_id)
      submission = Submission.lock.find(document.submission_id)
      document.lock!
      next unless document.status == "pending"

      if answer
        document.update!(status: answer.status, answer.status == "extracted" ? :extraction : :rejection => answer.body,
                         settled_at: Time.current, next_attempt_at: nil)
      elsif document.attempts >= MAX_ATTEMPTS
        document.update!(status: "failed", settled_at: Time.current, next_attempt_at: nil)
      end
      SubmissionRun.advance!(submission) if document.settled?
    end
  end
end
