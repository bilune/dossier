# A reviewer's decision on a case waiting for a person (c4.md §2, "Customer compliance analyst"):
# approve, reject or request information, always with a reason. Append-only; the status change it
# causes commits with it.
class Review < ApplicationRecord
  ACTIONS = %w[approve reject request_information].freeze
  CHANNELS = %w[console api].freeze
  OUTCOMES = { "approve" => "approved", "reject" => "rejected" }.freeze
  REVIEWABLE = "needs_review".freeze
  MAX_REASON_LENGTH = 2000
  MAX_REVIEWER_LENGTH = 120
  NO_DECISION = "none".freeze

  # Tenants are not readable under the API role, so the foreign key alone guards this reference.
  belongs_to :tenant, optional: true
  belongs_to :submission
  belongs_to :rfi, optional: true

  class NotReviewable < StandardError; end
  class Invalid < StandardError; end

  validates :action, inclusion: { in: ACTIONS }
  validates :channel, inclusion: { in: CHANNELS }
  # Postgres cannot store a null byte in text.
  validates :reason, presence: true, length: { maximum: MAX_REASON_LENGTH }, format: { without: /\u0000/ }
  validates :reviewer, presence: true, length: { maximum: MAX_REVIEWER_LENGTH }, format: { without: /\u0000/ }

  def readonly? = persisted?

  def self.valid_reviewer?(name) = new(reviewer: name.to_s.strip).tap(&:validate).errors[:reviewer].empty?

  # Approves, rejects or requests information for the chosen checks. Refuses a case that is not
  # waiting for review, one decided again since the reviewer read it (`decision_id`, when given), and
  # an incomplete action, without changing anything.
  def self.record!(submission, action:, reason:, reviewer:, channel:, checks: [], decision_id: nil)
    submission.with_lock do
      raise NotReviewable, "submission is #{submission.status}, not #{REVIEWABLE}" unless submission.status == REVIEWABLE
      if decision_id && (submission.decisions.order(:created_at).last&.id || NO_DECISION) != decision_id
        raise NotReviewable, "the case was decided again since you opened it; review it again"
      end

      review = new(tenant_id: submission.tenant_id, submission:, action:, reason: reason.to_s.strip,
                   reviewer: reviewer.to_s.strip, channel:, previous_status: submission.status, created_at: Time.current)
      raise Invalid, review.errors.full_messages.to_sentence unless review.valid?

      if action == "request_information"
        review.rfi = open_rfi!(submission, checks)
      else
        submission.transition_to!(OUTCOMES.fetch(action))
        submission.check_runs.with_timer.update_all(next_run_at: nil, updated_at: Time.current)
      end
      review.save!
      review
    end
  end

  def self.open_rfi!(submission, checks)
    Rfi.open_for_checks!(submission, checks: checks.compact_blank)
    submission.rfis.open.sole
  rescue Rfi::InvalidRequest, Legajo::CountryPack::VersionMismatch => error
    raise Invalid, error.message
  end
  private_class_method :open_rfi!
end
