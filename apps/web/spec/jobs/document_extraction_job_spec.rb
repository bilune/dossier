require "rails_helper"

RSpec.describe DocumentExtractionJob do
  let(:submission) { create(:submission) }
  let!(:document) { create(:document, submission:, document_type: "poder") }
  let(:endpoint) { %r{\Ahttp://localhost:8091/documents/extract\?as_of=\d{4}-\d{2}-\d{2}&document_type=poder\z} }

  def extraction(findings = []) = build(:document, :extracted, document_type: "poder", content: document.content, findings:).extraction

  def perform = described_class.perform_now

  it "stores the extraction of the document's own bytes" do
    stub_request(:post, endpoint).with(body: document.content, headers: { "Content-Type" => "application/pdf" })
                                 .to_return(status: 200, body: extraction.to_json)
    perform

    expect(document.reload).to have_attributes(status: "extracted", extraction:, attempts: 1, next_attempt_at: nil)
  end

  it "stores an intake rejection" do
    rejection = { sha256: document.sha256, status: "rejected", page_count: 0, document_type: nil, confidence: nil,
                  declared_type: nil, errors: [ { code: "illegible", message: "no readable text", page: nil } ], warnings: [] }
    stub_request(:post, endpoint).to_return(status: 422, body: rejection.to_json)
    perform

    expect(document.reload).to have_attributes(status: "rejected", rejection: rejection.deep_stringify_keys)
  end

  it "does not trust an extraction of other bytes" do
    stub_request(:post, endpoint).to_return(status: 200, body: extraction.merge("document_sha256" => "0" * 64).to_json)
    perform

    expect(document.reload).to have_attributes(status: "pending", attempts: 1)
    expect(document.next_attempt_at).to be > Time.current
  end

  it "retries with backoff and marks the document failed on the fifth failure" do
    stub_request(:post, endpoint).to_raise(Errno::ECONNREFUSED)
    SubmissionRun.start!(submission)

    5.times do
      perform
      travel_to((document.reload.next_attempt_at || Time.current) + 1.second)
    end

    expect(document.reload).to have_attributes(status: "failed", attempts: 5)
    expect(CheckRun.find_by!(check_code: "document_poder"))
      .to have_attributes(state: "completed", outcome: "unverified", reason_code: "extraction_unavailable")
  end

  it "evaluates the document's check once it settles" do
    stub_request(:post, endpoint).to_return(status: 200, body: extraction([ "poder_expired" ]).to_json)
    SubmissionRun.start!(submission)
    perform

    expect(CheckRun.find_by!(check_code: "document_poder")).to have_attributes(outcome: "fail", reason_code: "poder_expired")
  end
end
