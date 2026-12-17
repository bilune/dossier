class WebhookEndpoint < ApplicationRecord
  include PublicIdentifiable

  # Every integration runs locally, so deliveries may only reach loopback addresses, hosts under the
  # reserved .test domain, or hosts listed in DOSSIER_WEBHOOK_ALLOWED_HOSTS.

  self.public_id_prefix = "whe"

  belongs_to :tenant

  scope :active, -> { where(disabled_at: nil) }

  validates :url, length: { maximum: 2048 }
  validate :url_is_allowed

  before_create { self.signing_secret = "whsec_#{SecureRandom.base58(32)}" }

  def self.allowed_host?(host)
    host = host.downcase
    extra = ENV.fetch("DOSSIER_WEBHOOK_ALLOWED_HOSTS", "").downcase.split(",").map(&:strip)
    host == "localhost" || host.end_with?(".test") || loopback?(host) || extra.include?(host)
  end

  def self.loopback?(host)
    IPAddr.new(host).loopback?
  rescue IPAddr::Error
    false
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
