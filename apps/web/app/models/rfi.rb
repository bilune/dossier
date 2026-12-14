# A request for information (argentina.md "The pending_rfi loop"): the items a case asks the
# applicant for, opened by a rule or an analyst, answered with new documents or expired.
class Rfi < ApplicationRecord
  include PublicIdentifiable

  self.public_id_prefix = "rfi"

  # Tenants are not readable under the API role, so the foreign key alone guards this reference.
  belongs_to :tenant, optional: true
  belongs_to :submission
  belongs_to :decision, optional: true

  scope :open, -> { where(status: "open") }

  class InvalidRequest < StandardError; end

  # An analyst asks for the gaps of chosen checks on a case waiting for review.
  def self.open_for_checks!(submission, checks:)
    raise InvalidRequest, "no checks chosen" if checks.empty?

    submission.with_lock do
      raise InvalidRequest, "submission is #{submission.status}, not needs_review" unless submission.status == "needs_review"

      rule_pack = submission.pinned_pack.rule_pack
      check_runs = submission.check_runs.where(check_code: checks).index_by(&:check_code)
      items = checks.map do |code|
        check_run = check_runs[code] or raise InvalidRequest, "no check #{code}"
        rule_pack.rfi_item(code, check_run.reason_code) or raise InvalidRequest, "nothing to request for #{code}"
      end
      open!(submission, items:, opened_by: "analyst")
      submission.transition_to!("pending_rfi")
    end
  end

  def self.open!(submission, items:, opened_by:, decision: nil, now: Time.current)
    policy = submission.pinned_pack.policy(submission.policy_id)
    create!(tenant_id: submission.tenant_id, submission:, decision:, items:, opened_by:,
            expires_at: now + policy.rfi_expires_in_days.days)
  end

  def requested_document_types = items.filter_map { it["document_type"] }.uniq

  def answer!(documents)
    update!(status: "answered", document_ids: documents.map(&:public_id), answered_at: Time.current)
  end

  def expire! = update!(status: "expired", expired_at: Time.current)
end
