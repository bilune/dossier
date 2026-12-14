require "rails_helper"

RSpec.describe "POST /v1/submissions/{id}/run" do
  let(:tenant) { create(:tenant) }
  let(:headers) { api_headers(tenant) }
  let(:submission) { create(:submission, tenant:) }

  def run_submission(extra = {}) = post("/v1/submissions/#{submission.public_id}/run", headers: headers.merge(extra))

  def status_events
    OutboxEvent.where(subject_id: submission.id, event_type: "submission.status_updated").order(:created_at)
               .map { it.payload.dig("data", "submission", "status") }
  end

  it "moves the submission to processing and plans the policy's checks" do
    run_submission

    assert_response_schema_confirm(202)
    expect(submission.reload).to have_attributes(status: "processing", policy_id: "pol_ar_default", pack_version: "0.3.0")
    expect(ConnectorTask.pluck(:capability)).to contain_exactly(
      "entity.tax_status", "tax.apocryphal", "entity.registration", "credit.debts", "credit.rejected_checks"
    )
    expect(ConnectorTask.all).to all(have_attributes(country: "ar", status: "pending", run_generation: 1,
                                                     identifiers: [ [ "ar.cuit", "30799900013" ] ]))
  end

  it "pins the policy requested at intake" do
    tenant.update!(auto_approve_enabled: true)
    submission.update!(policy_id: "pol_ar_auto_approve")
    run_submission

    expect(submission.reload).to have_attributes(status: "processing", policy_id: "pol_ar_auto_approve")
  end

  it "pins the configured reference date instead of today" do
    allow(Rails.configuration.x).to receive(:reference_date).and_return(Date.new(2026, 12, 1))
    run_submission

    expect(submission.reload.reference_date).to eq(Date.new(2026, 12, 1))
  end

  it "refuses an auto-approve policy once the tenant is no longer enabled, and plans nothing", :aggregate_failures do
    submission.update!(policy_id: "pol_ar_auto_approve")
    run_submission

    expect(response).to have_http_status(:unprocessable_content)
    expect(response.parsed_body.dig("error", "fields", 0)).to include("field" => "policy_id", "code" => "auto_approve_not_enabled")
    expect(submission.reload.status).to eq("pending")
    expect(CheckRun.count + ConnectorTask.count).to eq(0)
  end

  it "refuses a policy removed from the pack since intake and plans nothing", :aggregate_failures do
    submission.update_columns(policy_id: "pol_ar_retired")
    run_submission

    expect(response).to have_http_status(:unprocessable_content)
    assert_response_schema_confirm(422)
    expect(response.parsed_body.dig("error", "fields", 0, "field")).to eq("policy_id")
    expect(submission.reload.status).to eq("pending")
    expect(CheckRun.count + ConnectorTask.count).to eq(0)
  end

  it "plans a check per required document type and per uploaded optional type" do
    create(:document, submission:, document_type: "poder")
    run_submission

    expect(CheckRun.pluck(:check_code)).to contain_exactly(
      "business_existence", "apocryphal_invoicer", "registry_existence", "credit_signal",
      "document_constancia_inscripcion_arca", "document_estatuto", "document_acta_designacion_autoridades",
      "document_dni", "document_poder", "ownership", "applicant_authorization", "control_proof", "watchlists"
    )
  end

  it "evaluates document checks whose documents are already settled" do
    run_submission

    expect(CheckRun.find_by!(check_code: "document_estatuto"))
      .to have_attributes(state: "completed", outcome: "fail", reason_code: "document_missing")
  end

  it "writes task payloads that match their contract" do
    run_submission

    ConnectorTask.find_each do |task|
      payload = task.slice(:capability, :country, :identifiers, :use, :trace_context)
      expect(ConnectorTask::TASK_SCHEMA.valid?(payload)).to be(true)
      expect(task.use).to eq("decision")
    end
  end

  it "takes the submission to a final status once the worker completes every task" do
    run_submission
    complete_task(tax_status_task(submission), outcome: "ok", status: "active")
    complete_other_tasks

    ConnectorResultsJob.perform_now

    expect(CheckRun.find_by!(check_code: "business_existence")).to have_attributes(state: "completed", outcome: "pass")
    expect(CheckRun.all).to all(have_attributes(state: "completed"))
    expect(status_events).to eq(%w[processing pending_rfi])
  end

  it "refuses to run a submission that is not pending" do
    run_submission
    run_submission

    expect(response).to have_http_status(:conflict)
    assert_response_schema_confirm(409)
    expect(ConnectorTask.count).to eq(5)
  end

  it "replays the original answer for a repeated Idempotency-Key" do
    run_submission("Idempotency-Key" => "run-1")
    run_submission("Idempotency-Key" => "run-1")

    expect(response).to have_http_status(:accepted)
    expect(ConnectorTask.count).to eq(5)
  end

  it "keeps an Idempotency-Key used on a 404" do
    post "/v1/submissions/sub_#{'0' * 32}/run", headers: headers.merge("Idempotency-Key" => "run-1")
    run_submission("Idempotency-Key" => "run-1")

    expect(response).to have_http_status(:unprocessable_content)
    expect(response.parsed_body.dig("error", "code")).to eq("idempotency_key_reused")
  end

  it "answers 404 for another tenant's submission" do
    post "/v1/submissions/#{create(:submission).public_id}/run", headers: headers

    expect(response).to have_http_status(:not_found)
    assert_response_schema_confirm(404)
    expect(ConnectorTask.count).to eq(0)
  end

  it "carries one trace from the request through the task to the collector" do
    run_submission
    task = tax_status_task(submission)
    complete_task(task, outcome: "ok", status: "active")
    ConnectorResultsJob.perform_now

    spans = SPAN_EXPORTER.finished_spans.index_by(&:name)
    run_trace = spans.fetch("verification.run").hex_trace_id
    expect(task.trace_context["traceparent"]).to start_with("00-#{run_trace}-")
    expect(spans.fetch("connector_task.collect").hex_trace_id).to eq(run_trace)
  end
end
