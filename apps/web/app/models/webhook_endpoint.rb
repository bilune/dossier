class WebhookEndpoint < ApplicationRecord
  include PublicIdentifiable

  self.public_id_prefix = "whe"

  belongs_to :tenant

  scope :active, -> { where(disabled_at: nil) }

  validates :url, length: { maximum: 2048 }
  validate :url_is_http

  before_create { self.signing_secret = "whsec_#{SecureRandom.base58(32)}" }

  private

  def url_is_http
    uri = URI.parse(url.to_s)
    errors.add(:url, :invalid_url) unless uri.is_a?(URI::HTTP) && uri.host.present?
  rescue URI::InvalidURIError
    errors.add(:url, :invalid_url)
  end
end
