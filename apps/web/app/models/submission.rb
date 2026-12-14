class Submission < ApplicationRecord
  STATUSES = %w[pending processing needs_review pending_rfi approved rejected].freeze

  belongs_to :tenant

  validates :country_code, presence: true
  validates :status, inclusion: { in: STATUSES }
end
