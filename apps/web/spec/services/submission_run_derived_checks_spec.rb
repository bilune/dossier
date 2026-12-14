require "rails_helper"

RSpec.describe SubmissionRun do
  let(:submission) { create(:submission, declared_beneficial_owners: []) }
  let(:ownership) { CheckRun.find_by!(submission:, check_code: "ownership") }

  def run_with_sources_answered
    described_class.start!(submission)
    complete_task(tax_status_task(submission), outcome: "ok", status: "active")
    complete_other_tasks
    ConnectorResultsJob.perform_now
  end

  it "keeps a derived check pending until its documents settle", :aggregate_failures do
    register = create(:document, submission:, document_type: "registro_acciones")
    run_with_sources_answered

    expect(ownership.state).to eq("pending")
    expect(described_class.stuck?(submission.reload)).to be(false)

    register.update!(status: "extracted", settled_at: Time.current, extraction: label_extraction("30799900013-registro"))
    described_class.advance!(submission)

    expect(ownership.reload).to have_attributes(state: "completed", outcome: "warn", reason_code: "bo_declaration_mismatch")
    expect(ownership.evaluated_inputs).to include("kind" => "derived", "signals" => include("register" => "extracted"))
    expect(ownership.evidence_refs).to contain_exactly(include("document_id" => register.public_id))
  end

  it "runs a derived check again when an RFI answer brings one of its documents", :aggregate_failures do
    run_with_sources_answered
    expect(submission.reload.status).to eq("pending_rfi")
    expect(ownership).to have_attributes(attempt: 1, reason_code: "register_missing")

    register = create(:document, :extracted, submission:, document_type: "registro_acciones",
                                             extraction: label_extraction("30799900013-registro"))
    described_class.answer_rfi!(submission, [ register.public_id ])

    expect(ownership.reload).to have_attributes(attempt: 2, state: "completed", reason_code: "bo_declaration_mismatch")
    expect(CheckRun.find_by!(submission:, check_code: "document_registro_acciones")).to have_attributes(state: "completed")
  end

  it "starts a running derived check again when an RFI answer brings one of its documents", :aggregate_failures do
    run_with_sources_answered
    ownership.update!(state: "running", outcome: nil, reason_code: nil)
    register = create(:document, :extracted, submission:, document_type: "registro_acciones",
                                             extraction: label_extraction("30799900013-registro"))
    described_class.answer_rfi!(submission, [ register.public_id ])

    expect(ownership.reload).to have_attributes(attempt: 2, state: "completed", reason_code: "bo_declaration_mismatch")
  end

  it "reads only the documents an RFI answer brought", :aggregate_failures do
    run_with_sources_answered
    create(:document, :extracted, submission:, document_type: "registro_acciones", extraction: label_extraction("30799900013-registro"))
    acta = create(:document, :extracted, submission:, document_type: "acta_designacion_autoridades",
                                         extraction: label_extraction("30799900013-acta"))
    described_class.answer_rfi!(submission, [ acta.public_id ])

    expect(ownership.reload).to have_attributes(attempt: 2, reason_code: "register_missing")
  end

  it "refuses an RFI answer for a case pinned to an undeployed pack, keeping the RFI open" do
    run_with_sources_answered
    acta = create(:document, :extracted, submission:, document_type: "acta_designacion_autoridades")
    submission.update!(pack_version: "0.0.1")

    expect { described_class.answer_rfi!(submission, [ acta.public_id ]) }.to raise_error(SubmissionRun::InvalidStatus)
    expect(submission.rfis.sole.status).to eq("open")
  end

  it "reports rather than raises for a waiting case pinned to an undeployed pack" do
    create(:document, submission:, document_type: "registro_acciones")
    run_with_sources_answered
    submission.update!(pack_version: "0.0.1")

    expect(described_class.stuck?(submission)).to be(false)
  end
end
