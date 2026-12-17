require "rails_helper"

RSpec.describe Dossier::TenantScope, ".within" do
  let(:tenant) { create(:tenant) }
  let!(:endpoint) { create(:webhook_endpoint, tenant:) }
  let!(:other_event) { OutboxEvent.find_by!(subject_id: create(:submission).id) }
  let!(:own_event) { OutboxEvent.find_by!(subject_id: create(:submission, tenant:).id) }
  let!(:other_endpoint) { create(:webhook_endpoint) }

  it "refuses a delivery that points at another tenant's event, even past model validations" do
    row = { tenant_id: tenant.id, outbox_event_id: other_event.id, webhook_endpoint_id: endpoint.id }

    expect { described_class.within(tenant.id) { WebhookDelivery.insert!(row) } }
      .to raise_error(ActiveRecord::InvalidForeignKey)
  end

  it "refuses a delivery that points at another tenant's endpoint" do
    row = { tenant_id: tenant.id, outbox_event_id: own_event.id, webhook_endpoint_id: other_endpoint.id }

    expect { described_class.within(tenant.id) { WebhookDelivery.insert!(row) } }
      .to raise_error(ActiveRecord::InvalidForeignKey)
  end
end
