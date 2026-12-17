require "rails_helper"

RSpec.describe Submission do
  it "refuses a status outside the lifecycle in the database" do
    submission = create(:submission)

    expect { submission.update_column(:status, "archived") }
      .to raise_error(ActiveRecord::StatementInvalid, /submissions_status/)
  end

  it "round-trips its public ID" do
    submission = create(:submission)

    expect(submission.public_id).to match(/\Asub_\h{32}\z/)
    expect(described_class.find_by_public_id!(submission.public_id)).to eq(submission)
  end

  describe "outbox events" do
    let!(:submission) { create(:submission) }

    it "records submission.created with the submission" do
      event = OutboxEvent.sole

      expect(event).to have_attributes(event_type: "submission.created", subject_id: submission.id, tenant_id: submission.tenant_id)
      expect(event.payload).to include("id" => event.public_id, "type" => "submission.created")
    end

    it "commits a status change together with its event" do
      submission.transition_to!("processing")

      event = OutboxEvent.where(event_type: "submission.status_updated").sole
      expect(event.payload["data"]).to include("previous_status" => "pending")
      expect(event.payload.dig("data", "submission", "status")).to eq("processing")
    end

    it "raises on a transition the lifecycle does not allow and changes nothing" do
      submission.transition_to!("processing")
      submission.transition_to!("rejected")

      expect { submission.transition_to!("processing") }.to raise_error(Submission::IllegalTransition, "rejected -> processing")
      expect(submission.reload.status).to eq("rejected")
      expect(OutboxEvent.where(event_type: "submission.status_updated").count).to eq(2)
    end

    it "allows only the lifecycle's transitions" do
      allowed = [ %w[pending processing], %w[processing needs_review], %w[processing pending_rfi], %w[processing approved],
                  %w[processing rejected], %w[needs_review pending_rfi], %w[needs_review approved], %w[needs_review rejected],
                  %w[pending_rfi processing], %w[pending_rfi needs_review] ]

      Submission::STATUSES.product(Submission::STATUSES).reject { |from, to| from == to }.each do |from, to|
        submission.update_column(:status, from)
        attempt = -> { submission.transition_to!(to) }
        allowed.include?([ from, to ]) ? expect(&attempt).not_to(raise_error) : expect(&attempt).to(raise_error(Submission::IllegalTransition))
      end
    end

    it "records nothing for a transition to the current status" do
      expect([ submission.transition_to!("pending"), submission.transition_to!(:pending) ]).to eq([ false, false ])
      expect(OutboxEvent.where(event_type: "submission.status_updated")).to be_empty
    end

    it "reports the status actually replaced when another instance moved it first" do
      stale = described_class.find(submission.id)
      submission.transition_to!("processing")
      stale.transition_to!("needs_review")

      expect(OutboxEvent.where(event_type: "submission.status_updated").order(:created_at).last.payload.dig("data", "previous_status"))
        .to eq("processing")
    end

    it "rolls back the event with the status change" do
      submission
      expect do
        described_class.transaction do
          submission.transition_to!("processing")
          raise ActiveRecord::Rollback
        end
      end.not_to change(OutboxEvent, :count)
      expect(submission.reload.status).to eq("pending")
    end

    it "writes the event under the API role's row-level security" do
      tenant = create(:tenant)
      Dossier::TenantScope.within(tenant.id) { create(:submission, tenant:).transition_to!("processing") }

      expect(OutboxEvent.where(tenant:).pluck(:event_type)).to contain_exactly("submission.created", "submission.status_updated")
    end
  end
end
