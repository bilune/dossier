require "rails_helper"

RSpec.describe DocumentExtractionJob do
  let(:submission) { create(:submission) }
  let!(:document) { create(:document, submission:, document_type: "poder") }
  let(:answers) { build(:document, :extracted, document_type: "poder", content: document.content) }
  let(:validate_url) { "http://localhost:8091/documents/validate?declared_type=poder" }
  let(:extract_url) { %r{\Ahttp://localhost:8091/documents/extract\?as_of=\d{4}-\d{2}-\d{2}&document_type=poder\z} }

  def answer(validation: answers.validation, extraction: answers.extraction, extract_status: 200)
    stub_request(:post, validate_url).with(body: document.content, headers: { "Content-Type" => "application/pdf" })
                                     .to_return(status: 200, body: validation.to_json)
    stub_request(:post, extract_url).with(body: document.content).to_return(status: extract_status, body: extraction.to_json)
  end

  def perform = described_class.perform_now

  context "when the submission has not run yet" do
    it "leaves its documents alone" do
      perform

      expect(document.reload).to have_attributes(status: "pending", attempts: 0)
    end
  end

  context "when the submission runs" do
    before { SubmissionRun.start!(submission) }

    it "stores the validation and the extraction of the document's own bytes" do
      answer
      perform

      expect(document.reload).to have_attributes(status: "extracted", validation: answers.validation,
                                                 extraction: answers.extraction, attempts: 1, next_attempt_at: nil)
    end

    it "stores a rejected validation without extracting" do
      rejection = answers.validation.merge("status" => "rejected", "errors" => [ { "code" => "illegible", "message" => "x", "page" => nil } ])
      answer(validation: rejection)
      perform

      expect(document.reload).to have_attributes(status: "rejected", validation: rejection, extraction: nil)
      expect(a_request(:post, extract_url)).not_to have_been_made
    end

    it "does not trust answers about other bytes or another type" do
      answer(extraction: answers.extraction.merge("document_type" => "acta_designacion_autoridades"))
      perform
      answer(validation: answers.validation.merge("sha256" => "0" * 64))
      travel_to(document.reload.next_attempt_at + 1.second) { perform }

      expect(document.reload).to have_attributes(status: "pending", attempts: 2)
    end

    it "retries a bodyless answer" do
      stub_request(:post, validate_url).to_return(status: 204)
      perform

      expect(document.reload).to have_attributes(status: "pending", attempts: 1)
    end

    it "retries with backoff and marks the document failed on the fifth failure" do
      stub_request(:post, validate_url).to_raise(Errno::ECONNREFUSED)
      5.times do
        perform
        travel_to((document.reload.next_attempt_at || Time.current) + 1.second)
      end

      expect(document.reload).to have_attributes(status: "failed", attempts: 5)
      expect(CheckRun.find_by!(check_code: "document_poder")).to have_attributes(outcome: "unverified", reason_code: "extraction_unavailable")
    end

    it "fails a document whose last claim never finished" do
      document.update!(attempts: described_class::MAX_ATTEMPTS, next_attempt_at: 1.minute.ago)
      perform

      expect(document.reload).to have_attributes(status: "failed", attempts: described_class::MAX_ATTEMPTS + 1)
      expect(a_request(:post, validate_url)).not_to have_been_made
    end

    it "drops an answer once a later claim superseded its own" do
      stub_request(:post, validate_url).to_return do
        document.update_columns(attempts: 2)
        { status: 200, body: answers.validation.to_json }
      end
      stub_request(:post, extract_url).to_return(status: 200, body: answers.extraction.to_json)
      perform

      expect(document.reload).to have_attributes(status: "pending", attempts: 2)
    end

    it "extracts against the date the run pinned, even after midnight" do
      answer
      travel 1.day
      perform

      expect(a_request(:post, "http://localhost:8091/documents/extract?as_of=#{submission.reload.reference_date.iso8601}&document_type=poder"))
        .to have_been_made
    end

    it "evaluates the document's check once it settles" do
      answer(extraction: build(:document, :extracted, document_type: "poder", content: document.content, findings: [ "poder_expired" ]).extraction)
      perform

      expect(CheckRun.find_by!(check_code: "document_poder")).to have_attributes(outcome: "fail", reason_code: "poder_expired")
    end
  end

  it "keeps extracted values out of the SQL log" do
    SubmissionRun.start!(submission)
    extraction = answers.extraction.merge("fields" => { "name" => { "status" => "grounded", "value" => "QUIROGA", "page" => 1, "start" => 0, "end" => 7, "reason" => nil } })
    answer(extraction:)
    log = StringIO.new
    original, ActiveRecord::Base.logger = ActiveRecord::Base.logger, ActiveSupport::Logger.new(log)
    begin
      perform
    ensure
      ActiveRecord::Base.logger = original
    end

    expect(document.reload.extraction.dig("fields", "name", "value")).to eq("QUIROGA")
    expect(log.string).not_to include("QUIROGA")
  end
end
