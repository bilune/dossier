require "rails_helper"

# The pending_rfi loop: a run without documents asks for them, the client uploads and answers.
RSpec.describe "POST /v1/submissions/{id}/rfi_responses" do
  let(:tenant) { create(:tenant) }
  let(:submission) { create(:submission, tenant:) }
  let(:required) { %w[acta_designacion_autoridades constancia_inscripcion_arca dni estatuto] }

  def answer(document_ids, headers: {})
    post "/v1/submissions/#{submission.public_id}/rfi_responses", params: { document_ids: }.to_json,
                                                                  headers: api_headers(tenant, "Content-Type" => "application/json").merge(headers)
  end

  def status_events
    OutboxEvent.where(subject_id: submission.id, event_type: "submission.status_updated").order(:created_at)
               .map { it.payload.dig("data", "submission") }
  end

  def run_without_documents
    SubmissionRun.start!(submission)
    complete_task(tax_status_task(submission), outcome: "ok", status: "active")
    complete_other_tasks
    ConnectorResultsJob.perform_now
  end

  def attempts = CheckRun.where(submission:).order(:check_code).pluck(:check_code, :attempt).to_h

  it "opens an RFI for the missing documents and announces it in the status webhook", :aggregate_failures do
    run_without_documents

    expect(submission.reload.status).to eq("pending_rfi")
    event = status_events.last
    expect(event["status"]).to eq("pending_rfi")
    documents, ownership = event.dig("rfi", "items").partition { it["check"].start_with?("document_") }
    expect(documents).to all(include("code" => "rfi.document_missing"))
    expect(documents.pluck("document_type")).to eq(required)
    expect(ownership).to contain_exactly(include("code" => "rfi.shareholder_register_missing", "document_type" => "registro_acciones"))
    expect(Rfi.sole).to have_attributes(status: "open", opened_by: "rule", decision: Decision.sole)
  end

  it "re-runs only the checks reading the answered types and asks again for what is still missing", :aggregate_failures do
    run_without_documents
    estatuto = create(:document, :extracted, submission:, document_type: "estatuto")
    answer([ estatuto.public_id ])

    expect(response).to have_http_status(:accepted)
    assert_response_schema_confirm(202)
    expect(attempts.select { |_, attempt| attempt > 1 }.keys).to eq(%w[applicant_authorization control_proof document_estatuto watchlists])
    expect(CheckRun.find_by!(check_code: "document_estatuto")).to have_attributes(outcome: "pass")
    expect(status_events.pluck("status")).to eq(%w[processing pending_rfi processing pending_rfi])
    expect(Rfi.order(:created_at).pluck(:status)).to eq(%w[answered open])
    expect(Rfi.order(:created_at).first.document_ids).to eq([ estatuto.public_id ])
  end

  it "routes the case to review once the policy's RFI rounds are used" do
    run_without_documents
    %w[estatuto dni].each do |document_type|
      answer([ create(:document, :extracted, submission:, document_type:).public_id ])
    end

    expect(status_events.pluck("status")).to eq(%w[processing pending_rfi processing pending_rfi processing needs_review])
  end

  it "refuses an answer outside pending_rfi" do
    answer([ create(:document, submission:).public_id ])

    expect(response).to have_http_status(:conflict)
  end

  it "refuses a document uploaded before the RFI even of a requested type" do
    create(:document, :extracted, submission:, document_type: "estatuto", findings: %w[capital_mismatch])
    run_without_documents
    expect(Rfi.sole.requested_document_types).to include("estatuto")

    answer([ Document.sole.public_id ])
    expect(response).to have_http_status(:unprocessable_content)
  end

  it "refuses an unrequested type, an unknown document, an empty answer or an upload already replaced", :aggregate_failures do
    run_without_documents
    poder = create(:document, submission:, document_type: "poder")
    replaced = create(:document, :extracted, submission:, document_type: "estatuto")
    create(:document, :extracted, submission:, document_type: "estatuto", findings: %w[capital_mismatch])

    [ [ poder.public_id ], [ "doc_#{'0' * 32}" ], [], [ replaced.public_id ] ].each do |ids|
      answer(ids)
      expect(response).to have_http_status(:unprocessable_content)
    end
    expect(Rfi.sole.status).to eq("open")
  end

  it "expires an RFI answered past its deadline instead of accepting the answer", :aggregate_failures do
    run_without_documents
    estatuto = create(:document, :extracted, submission:, document_type: "estatuto")
    travel_to(Rfi.sole.expires_at + 1.second) { answer([ estatuto.public_id ]) }

    expect(response).to have_http_status(:conflict)
    expect(response.parsed_body.dig("error", "code")).to eq("rfi_expired")
    expect([ Rfi.sole.status, submission.reload.status ]).to eq(%w[expired needs_review])
  end

  it "shows the open RFI in the submission while the case waits on it" do
    run_without_documents
    get "/v1/submissions/#{submission.public_id}", headers: api_headers(tenant)

    assert_response_schema_confirm(200)
    expect(response.parsed_body.dig("rfi", "id")).to eq(Rfi.sole.public_id)
  end

  it "requires the RFI in a pending_rfi submission but not in a payload recorded before RFIs", :aggregate_failures do
    schema = RequestContract::DOCUMENT.schema("Submission")
    legacy = SubmissionSerializer.call(submission).as_json.except("rfi")

    expect(schema.valid?(legacy)).to be(true)
    expect(schema.valid?(legacy.merge("status" => "pending_rfi"))).to be(false)
    expect(schema.valid?(legacy.merge("status" => "pending_rfi", "rfi" => nil))).to be(false)
  end

  it "keeps a DNI that only warns, and a later upload, when replacing a failed one", :aggregate_failures do
    unclassified = create(:document, :extracted, submission:, document_type: "dni", warnings: %w[unclassified])
    create(:document, :extracted, submission:, document_type: "dni", findings: %w[barcode_mismatch])
    run_without_documents
    replacement = create(:document, :extracted, submission:, document_type: "dni")
    later = create(:document, :extracted, submission:, document_type: "dni", findings: %w[barcode_mismatch])
    answer([ replacement.public_id ])

    expect([ unclassified, later ].map { it.reload.superseded_at }).to eq([ nil, nil ])
    expect(CheckRun.find_by!(check_code: "document_dni").outcome).to eq("fail")
  end

  it "replaces a failed DNI with the one the answer brings and keeps the others", :aggregate_failures do
    valid = create(:document, :extracted, submission:, document_type: "dni")
    failed = create(:document, :extracted, submission:, document_type: "dni", findings: %w[barcode_mismatch])
    run_without_documents
    expect(Rfi.sole.items.pluck("code")).to include("rfi.dni_mismatch")

    replacement = create(:document, :extracted, submission:, document_type: "dni")
    answer([ replacement.public_id ])

    expect(failed.reload.superseded_at).to be_present
    expect(valid.reload.superseded_at).to be_nil
    expect(CheckRun.find_by!(check_code: "document_dni")).to have_attributes(attempt: 2, outcome: "pass")
  end

  it "accepts uploads while the case waits on the RFI" do
    run_without_documents
    post "/v1/submissions/#{submission.public_id}/documents?document_type=estatuto",
         params: "%PDF-1.7 synthetic", headers: api_headers(tenant, "Content-Type" => "application/pdf")

    expect(response).to have_http_status(:created)
  end
end
