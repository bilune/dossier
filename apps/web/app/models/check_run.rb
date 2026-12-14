class CheckRun < ApplicationRecord
  OUTCOMES = %w[pass fail warn unverified].freeze

  belongs_to :submission
  has_many :connector_tasks, dependent: :restrict_with_exception

  def complete!(outcome:, reason_code:, evidence_refs:)
    update!(state: "completed", outcome:, reason_code:, evidence_refs:, completed_at: Time.current)
  end
end
