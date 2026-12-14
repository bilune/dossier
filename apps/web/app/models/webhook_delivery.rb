class WebhookDelivery < ApplicationRecord
  MAX_ATTEMPTS = 10
  BASE_BACKOFF = 10.seconds
  MAX_BACKOFF = 1.hour

  belongs_to :outbox_event
  belongs_to :webhook_endpoint

  scope :due, -> { where(status: "pending").where(next_attempt_at: ..Time.current) }

  def self.backoff(attempts) = [ BASE_BACKOFF * (2**(attempts - 1)), MAX_BACKOFF ].min

  # A sender whose claim was taken over after its lease expired no longer matches `attempts`, so
  # its late result is dropped instead of overwriting the newer attempt's.
  def record_success!(code)
    record!(status: "delivered", last_response_code: code, last_error: nil, delivered_at: Time.current)
  end

  def record_failure!(code: nil, error: nil)
    record!(status: attempts >= MAX_ATTEMPTS ? "failed" : "pending", last_response_code: code, last_error: error,
            next_attempt_at: Time.current + self.class.backoff(attempts))
  end

  private

  def record!(**attributes)
    self.class.where(id:, attempts:, status: "pending").update_all(attributes.merge(updated_at: Time.current))
  end
end
