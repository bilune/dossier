class Submission < ApplicationRecord
  STATUSES = %w[pending processing needs_review pending_rfi approved rejected].freeze
  COUNTRY_CODES = %w[ar].freeze
  PUBLIC_ID_PREFIX = "sub".freeze

  belongs_to :tenant

  validates :status, inclusion: { in: STATUSES }
  validates :external_id, length: { maximum: 255 }, format: { without: /\u0000/ }
  validate :country_code_supported
  validate :tax_id_valid

  normalizes :tax_id, with: ->(value) { Legajo::Cuit.normalize(value) }

  def self.find_by_public_id!(public_id)
    find(Legajo::PublicId.parse(PUBLIC_ID_PREFIX, public_id) || raise(ActiveRecord::RecordNotFound))
  end

  def public_id = Legajo::PublicId.generate(PUBLIC_ID_PREFIX, id)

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
