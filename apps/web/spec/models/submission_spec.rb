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
end
