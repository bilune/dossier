class WebhookEndpoint < ApplicationRecord
  include PublicIdentifiable

  # Every integration runs locally, so deliveries may only reach loopback addresses, hosts under the
  # reserved .test domain, or hosts listed in LEGAJO_WEBHOOK_ALLOWED_HOSTS.
  LOCAL_HOSTS = %w[localhost 127.0.0.1 ::1].freeze

  self.public_id_prefix = "whe"

  belongs_to :tenant

  scope :active, -> { where(disabled_at: nil) }

  validates :url, length: { maximum: 2048 }
  validate :url_is_allowed

  before_create { self.signing_secret = "whsec_#{SecureRandom.base58(32)}" }

  def self.allowed_host?(host)
    extra = ENV.fetch("LEGAJO_WEBHOOK_ALLOWED_HOSTS", "").split(",").map(&:strip)
    LOCAL_HOSTS.include?(host) || host.end_with?(".test") || extra.include?(host)
  end

  def self.allowed_uri?(uri)
    uri.is_a?(URI::HTTP) && uri.hostname.present? && (1..65_535).cover?(uri.port) && allowed_host?(uri.hostname)
  end

  private

  def url_is_allowed
    errors.add(:url, :invalid_url) unless self.class.allowed_uri?(URI.parse(url.to_s))
  rescue URI::Error
    errors.add(:url, :invalid_url)
  end
end
