class Submission < ApplicationRecord
  include PublicIdentifiable

  STATUSES = %w[pending processing needs_review pending_rfi approved rejected].freeze
  COUNTRY_CODES = %w[ar].freeze

  self.public_id_prefix = "sub"

  belongs_to :tenant
  has_many :check_runs, dependent: :restrict_with_exception

  validates :status, inclusion: { in: STATUSES }
  validates :external_id, length: { maximum: 255 }, format: { without: /\u0000/ }
  validate :country_code_supported
  validate :tax_id_valid

  normalizes :tax_id, with: ->(value) { Legajo::Cuit.normalize(value) }

  after_create { OutboxEvent.record!(self, "submission.created") }

  # Changes the status and records the event in the caller's transaction, so neither commits
  # without the other. The row lock makes the previous status the one actually replaced; a
  # transition to the current status changes nothing and records nothing.
  def transition_to!(new_status)
    with_lock do
      previous_status = status
      next false if previous_status == new_status.to_s

      update!(status: new_status)
      OutboxEvent.record!(self, "submission.status_updated", previous_status:)
      true
    end
  end

  private

  def country_code_supported
    if country_code.blank?
      errors.add(:country_code, :required)
    elsif COUNTRY_CODES.exclude?(country_code)
      errors.add(:country_code, :unsupported_country)
    end
  end

  # Only `ar` is supported, so every tax ID is a CUIT.
  def tax_id_valid
    return errors.add(:tax_id, :required) if tax_id.blank?

    error = Legajo::Cuit.error(tax_id)
    errors.add(:tax_id, error) if error
  end
end
