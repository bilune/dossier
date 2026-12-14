# Runs every second as the database owner (config/recurring.yml): fans new outbox events out into
# deliveries, then sends the deliveries that are due.
class WebhookDispatchJob < ApplicationJob
  BATCH_SIZE = 100
  # Longer than the sender's open and read timeouts together, so a delivery is only reclaimed after
  # its sender gave up.
  LEASE = 1.minute

  def perform
    fan_out
    BATCH_SIZE.times do
      delivery = claim_next or break
      WebhookSender.call(delivery)
    end
  end

  private

  def fan_out
    OutboxEvent.transaction do
      OutboxEvent.unpublished.order(:created_at).limit(BATCH_SIZE).lock("FOR UPDATE SKIP LOCKED").each do |event|
        event.schedule_deliveries!
        event.update!(published_at: Time.current)
      end
    end
  end

  # Moving next_attempt_at past the lease claims a delivery without keeping a transaction open
  # during the HTTP call; if the sender dies, the delivery becomes due again when the lease ends.
  def claim_next
    WebhookDelivery.transaction do
      delivery = WebhookDelivery.due.order(:next_attempt_at).lock("FOR UPDATE SKIP LOCKED").first
      delivery&.tap { it.update!(attempts: it.attempts + 1, next_attempt_at: LEASE.from_now) }
    end
  end
end
