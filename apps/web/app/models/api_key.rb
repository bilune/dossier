# Only a SHA-256 digest of the token is stored; the token itself is shown once, at issue time.
class ApiKey < ApplicationRecord
  PREFIX_LENGTH = 8

  belongs_to :tenant

  scope :active, -> { where(revoked_at: nil) }

  def self.issue!(tenant:)
    token = "lgj_#{SecureRandom.base58(32)}"
    key = create!(tenant:, token_digest: digest(token), prefix: token.first(PREFIX_LENGTH))
    [ key, token ]
  end

  def self.authenticate(token)
    return if token.blank?

    active.find_by(token_digest: digest(token))
  end

  def self.digest(token)
    OpenSSL::Digest::SHA256.hexdigest(token)
  end
end
