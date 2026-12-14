# A case's timeline: status changes (as announced), decisions with each check's outcome, reviewer
# decisions and RFIs.
module SubmissionHistorySerializer
  # Same-instant events keep the order they happen in: an answer, then the decision or review, its RFI
  # and the status it leads to.
  ORDER = %w[rfi_answered rfi_expired decision review rfi_opened status_changed].freeze

  def self.call(submission)
    events = status_changes(submission) + decisions(submission) + reviews(submission) + rfis(submission)
    { data: events.sort_by { [ it[:at], ORDER.index(it[:type]) ] }.map { it.merge(at: it[:at].utc.iso8601(6)) } }
  end

  def self.status_changes(submission)
    OutboxEvent.where(event_type: "submission.status_updated", subject_id: submission.id).order(:created_at).map do |event|
      { type: "status_changed", at: event.created_at, status: event.payload.dig("data", "submission", "status") }
    end
  end

  def self.decisions(submission)
    submission.decisions.order(:created_at).map do |decision|
      { type: "decision", at: decision.created_at, outcome: decision.outcome, rule_pack: decision.rule_pack,
        policy_id: decision.policy_id, policy_version: decision.policy_version, auto_approve: decision.auto_approve,
        blockers: decision.blockers, checks: decision.checks.transform_values { it.slice("outcome", "reason_code") } }
    end
  end

  def self.reviews(submission)
    submission.reviews.order(:created_at).map do |review|
      { type: "review", at: review.created_at, action: review.action, reason: review.reason, reviewer: review.reviewer,
        channel: review.channel, rfi_id: review.rfi&.public_id }.compact
    end
  end

  def self.rfis(submission)
    submission.rfis.order(:created_at).flat_map do |rfi|
      [
        { type: "rfi_opened", at: rfi.created_at, rfi_id: rfi.public_id, opened_by: rfi.opened_by, items: rfi.items.pluck("code") },
        ({ type: "rfi_answered", at: rfi.answered_at, rfi_id: rfi.public_id, document_ids: rfi.document_ids } if rfi.answered_at),
        ({ type: "rfi_expired", at: rfi.expired_at, rfi_id: rfi.public_id } if rfi.expired_at)
      ].compact
    end
  end
  private_class_method :status_changes, :decisions, :reviews, :rfis
end
