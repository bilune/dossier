class CheckRun < ApplicationRecord
  OUTCOMES = %w[pass fail warn unverified].freeze
  TRANSITIONS = { "pending" => %w[running], "running" => %w[completed], "completed" => %w[running] }.freeze
  DOCUMENT_PREFIX = "document_".freeze

  belongs_to :submission
  has_many :connector_tasks, dependent: :restrict_with_exception

  scope :running, -> { where(state: "running") }
  scope :with_timer, -> { where.not(next_run_at: nil) }

  class IllegalTransition < StandardError; end

  def self.document_code(document_type) = "#{DOCUMENT_PREFIX}#{document_type}"

  def document_type
    check_code.delete_prefix(DOCUMENT_PREFIX) if check_code.start_with?(DOCUMENT_PREFIX)
  end

  # The connector tasks of the current attempt; earlier attempts' tasks stay for the audit trail.
  def current_tasks = connector_tasks.where(run_generation: attempt)

  def complete!(outcome:, reason_code:, evidence_refs:, evaluated_inputs: nil, next_run_at: nil)
    move_to("completed", outcome:, reason_code:, evidence_refs:, evaluated_inputs:, next_run_at:, completed_at: Time.current)
  end

  # A re-check or a re-plan: a new attempt whose tasks get new idempotency keys.
  def restart!
    move_to("running", attempt: attempt + 1, next_run_at: nil, outcome: nil, reason_code: nil, evidence_refs: [],
                       evaluated_inputs: nil, completed_at: nil)
  end

  private

  def move_to(new_state, **attributes)
    raise IllegalTransition, "#{state} -> #{new_state}" unless TRANSITIONS.fetch(state).include?(new_state)

    update!(state: new_state, **attributes)
  end
end
