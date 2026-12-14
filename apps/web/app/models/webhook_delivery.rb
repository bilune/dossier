class WebhookDelivery < ApplicationRecord
  MAX_ATTEMPTS = 10
  BASE_BACKOFF = 10.seconds
  MAX_BACKOFF = 1.hour

  belongs_to :outbox_event
  belongs_to :webhook_endpoint

  scope :due, -> { where(status: "pending").where(next_attempt_at: ..Time.current) }

  def self.backoff(attempts) = [ BASE_BACKOFF * (2**(attempts - 1)), MAX_BACKOFF ].min

  def record_success!(code)
    update!(status: "delivered", last_response_code: code, last_error: nil, delivered_at: Time.current)
  end

  def record_failure!(code: nil, error: nil)
    status = attempts >= MAX_ATTEMPTS ? "failed" : "pending"
    update!(status:, last_response_code: code, last_error: error, next_attempt_at: Time.current + self.class.backoff(attempts))
  end
end
