require "rails_helper"

# ADR 0020: tenant-scoped requests hand work over through rows; Solid Queue's tables, which hold every
# tenant's jobs, stay out of the API role's reach.
RSpec.describe Dossier::TenantScope, ".within" do
  it "gives the API role no privilege on any Solid Queue table" do
    granted = ActiveRecord::Base.connection.select_values(<<~SQL)
      SELECT DISTINCT table_name FROM information_schema.role_table_grants
      WHERE grantee = 'dossier_api' AND table_name LIKE 'solid_queue_%'
    SQL

    expect(granted).to be_empty
  end

  context "with the real adapter" do
    around do |example|
      WebhookDispatchJob.queue_adapter = :solid_queue
      example.run
    ensure
      WebhookDispatchJob.queue_adapter = :test
    end

    it "refuses an enqueue from inside a tenant scope" do
      tenant = create(:tenant)

      expect { described_class.within(tenant.id) { WebhookDispatchJob.perform_later } }
        .to raise_error(SolidQueue::Job::EnqueueError, /permission denied for table solid_queue_jobs/)
    end

    it "commits an owner enqueue with its transaction and drops it on rollback" do
      ActiveRecord::Base.transaction(requires_new: true) do
        WebhookDispatchJob.perform_later
        raise ActiveRecord::Rollback
      end
      expect(SolidQueue::Job.where(class_name: "WebhookDispatchJob")).to be_empty

      ActiveRecord::Base.transaction(requires_new: true) { WebhookDispatchJob.perform_later }
      expect(SolidQueue::Job.where(class_name: "WebhookDispatchJob").count).to eq(1)
    end
  end
end
