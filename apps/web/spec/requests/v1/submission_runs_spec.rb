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

  it "moves the submission to processing and dispatches the tax status task" do
    run_submission

    expect(response).to have_http_status(:accepted)
    assert_response_schema_confirm(202)
    expect(response.parsed_body["status"]).to eq("processing")
    expect(ConnectorTask.sole).to have_attributes(capability: "entity.tax_status", country: "ar", status: "pending",
                                                  identifiers: [ [ "ar.cuit", "30799900013" ] ])
  end

  it "writes a task payload that matches its contract" do
    run_submission
    task = ConnectorTask.sole

    payload = task.slice(:capability, :country, :identifiers, :use, :trace_context)
    expect(ConnectorTask::TASK_SCHEMA.valid?(payload)).to be(true)
    expect(task.use).to eq("decision")
  end

  it "takes the submission to a final status once the worker completes the task" do
    run_submission
    complete_task(ConnectorTask.sole, outcome: "ok", status: "active")

    ConnectorResultsJob.perform_now

    expect(submission.reload.status).to eq("needs_review")
    expect(CheckRun.sole).to have_attributes(state: "completed", outcome: "pass")
    expect(status_events).to eq(%w[processing needs_review])
  end

  it "refuses to run a submission that is not pending" do
    run_submission
    run_submission

    expect(response).to have_http_status(:conflict)
    assert_response_schema_confirm(409)
    expect(ConnectorTask.count).to eq(1)
  end

  it "replays the original answer for a repeated Idempotency-Key" do
    run_submission("Idempotency-Key" => "run-1")
    run_submission("Idempotency-Key" => "run-1")

    expect(response).to have_http_status(:accepted)
    expect(ConnectorTask.count).to eq(1)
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
    task = ConnectorTask.sole
    complete_task(task, outcome: "ok", status: "active")
    ConnectorResultsJob.perform_now

    spans = SPAN_EXPORTER.finished_spans.index_by(&:name)
    run_trace = spans.fetch("verification.run").hex_trace_id
    expect(task.trace_context["traceparent"]).to start_with("00-#{run_trace}-")
    expect(spans.fetch("connector_task.collect").hex_trace_id).to eq(run_trace)
  end
end
