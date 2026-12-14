# Runs every second as the database owner (config/recurring.yml), on its own queue: sends each
# pending document of a submission that has started running to the document pipeline and applies the
# answer. Extraction waits for the run so expiry findings are relative to the date the run pinned. The call
# runs outside any transaction; the claim pushes the next attempt past the call's deadline, and an
# answer from a claim that a later one superseded is dropped.
class DocumentExtractionJob < ApplicationJob
  queue_as :documents

  BATCH_SIZE = 10
  MAX_ATTEMPTS = 5
  BASE_DELAY = 2.minutes

  def perform
    BATCH_SIZE.times { extract_next or break }
  end

  private

  def extract_next
    claimed = claim or return false
    answer = if claimed.attempts <= MAX_ATTEMPTS
      Legajo::Tracing.tracer.in_span("document.extract", attributes: { "legajo.document_type" => claimed.document_type }) do
        DocpipeClient.call(claimed, as_of: claimed.submission.reference_date)
      end
    end
    apply(claimed, answer)
    true
  end

  def claim
    Document.transaction do
      document = Document.pending.joins(:submission).where.not(submissions: { status: "pending" })
                         .where("documents.next_attempt_at IS NULL OR documents.next_attempt_at <= ?", Time.current)
                         .order(:created_at).lock("FOR UPDATE OF documents SKIP LOCKED").first
      document&.tap { it.update!(attempts: it.attempts + 1, next_attempt_at: (BASE_DELAY * (2**it.attempts)).from_now) }
    end
  end

  # A claim past the attempt budget (its predecessor crashed mid-call) arrives here without an answer
  # and fails the document.
  def apply(claimed, answer)
    Document.transaction do
      submission = Submission.lock.find(claimed.submission_id)
      document = Document.without_content.lock.find(claimed.id)
      next unless document.status == "pending" && document.attempts == claimed.attempts

      if answer
        document.update!(status: answer.status, validation: answer.validation, extraction: answer.extraction,
                         settled_at: Time.current, next_attempt_at: nil)
        DocumentFacts.record!(document, submission) if document.status == "extracted"
      elsif document.attempts >= MAX_ATTEMPTS
        document.update!(status: "failed", settled_at: Time.current, next_attempt_at: nil)
      end
      SubmissionRun.advance!(submission) if document.settled?
    end
  end
end
