# The envelope is frozen when the event is recorded, so every delivery and replay sends the same body.
class OutboxEvent < ApplicationRecord
  include PublicIdentifiable

  self.public_id_prefix = "evt"

  # Tenants are not readable under the API role, so the foreign key alone guards this reference.
  belongs_to :tenant, optional: true
  has_many :webhook_deliveries, dependent: :restrict_with_exception

  scope :unpublished, -> { where(published_at: nil) }

  def self.record!(submission, event_type, **extra)
    id = SecureRandom.uuid
    created_at = Time.current
    payload = {
      id: Legajo::PublicId.generate(public_id_prefix, id),
      type: event_type,
      created_at: created_at.iso8601(6),
      data: { submission: SubmissionSerializer.call(submission), **extra }
    }
    create!(id:, tenant_id: submission.tenant_id, event_type:, subject_id: submission.id, payload:, created_at:)
  end

  # Schedules one delivery per active endpoint of the event's tenant.
  def schedule_deliveries!
    WebhookEndpoint.active.where(tenant_id:).find_each do |endpoint|
      webhook_deliveries.create!(tenant_id:, webhook_endpoint: endpoint)
    end
  end
end
