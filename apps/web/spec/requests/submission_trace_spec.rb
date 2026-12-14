require "rails_helper"

# c4.md §7.1 and ADR 0009: one trace per submission, and nothing identifying in what is exported.
RSpec.describe "Submission tracing" do
  let(:tenant) { create(:tenant) }
  let(:submission) { create(:submission, tenant:) }
  let(:acta) { label_extraction("30799900013-acta") }
  let!(:document) { create(:document, :extracted, submission:, status: "pending", document_type: "acta_designacion_autoridades", extraction: acta) }

  # Runs the case and extracts its document; answers the run's trace ID and the trace IDs the
  # pipeline was called with.
  def run_and_extract
    post "/v1/submissions/#{submission.public_id}/run", headers: api_headers(tenant)
    docpipe_traces = []
    stub_request(:post, %r{\Ahttp://localhost:8091/documents/(validate|extract)}).to_return do |request|
      docpipe_traces << trace_id(request.headers["Traceparent"])
      validated = build(:document, :extracted, document_type: document.document_type, content: document.content)
      { status: 200, body: (request.uri.path.end_with?("validate") ? validated.validation : acta).to_json }
    end
    DocumentExtractionJob.perform_now
    [ trace_id(submission.reload.trace_context["traceparent"]), docpipe_traces ]
  end

  # What must never be exported: the company's CUIT, its officers' DNIs and names.
  def identifying = %w[30799900013 30-79990001-3 90000001 90000002 PEREYRA GOMEZ]

  def trace_id(traceparent) = traceparent.to_s.split("-")[1]

  def traces_of(name) = SPAN_EXPORTER.finished_spans.select { it.name == name }.map(&:hex_trace_id)

  it "joins the run, document extraction, connector work and re-checks into one trace", :aggregate_failures do
    run_trace, docpipe_traces = run_and_extract
    complete_task(tax_status_task(submission), outcome: "unavailable")
    ConnectorResultsJob.perform_now
    SubmissionRun.recheck!(submission, submission.check_runs.find_by!(check_code: "business_existence"))

    expect(traces_of("verification.run")).to eq([ run_trace ])
    expect(docpipe_traces).to eq([ run_trace, run_trace ])
    %w[document.extract connector_task.collect verification.recheck].each { expect(traces_of(it)).to be_present.and all(eq(run_trace)) }
    expect(ConnectorTask.pluck(:trace_context).map { trace_id(it["traceparent"]) }).to all(eq(run_trace))
  end

  it "puts a reviewer's decision in the case's trace" do
    run_trace, = run_and_extract
    submission.update!(status: "needs_review")
    Review.record!(submission, action: "approve", reason: "Called the company", reviewer: "Ana", channel: "api")

    expect(traces_of("case.review")).to eq([ run_trace ])
  end

  it "keeps exception messages and unknown review actions out of exported spans", :aggregate_failures do
    run_and_extract
    submission.update!(status: "needs_review")
    expect { Review.record!(submission, action: "request_information", reason: "r", reviewer: "Ana", channel: "console", checks: [ "PEREYRA\n\tfrom PEREYRA" ]) }
      .to raise_error(Review::Invalid)
    expect { Review.record!(submission, action: "PEREYRA", reason: "r", reviewer: "Ana", channel: "console") }.to raise_error(Review::Invalid)

    expect(traces_of("case.review").size).to eq(2)
    expect(SPAN_EXPORTER.finished_spans.map { [ it.attributes, it.events&.map(&:attributes) ].to_json }.join).not_to include("PEREYRA")
  end

  it "exports no CUIT, DNI or name from a case's run or from a query that names them", :aggregate_failures do
    run_and_extract
    get "/v1/entities/ar.cuit:30799900013/relationships?kind=officer", headers: api_headers(tenant)
    get "/v1/persons/ar.dni:90000001/roles?name=JUAN+CARLOS+PEREYRA", headers: api_headers(tenant)
    get "/no/JUAN-CARLOS-PEREYRA", headers: api_headers(tenant)
    exported = SPAN_EXPORTER.finished_spans.map { [ it.name, it.attributes, it.events&.map(&:attributes) ].to_json }.join("\n")

    expect(SPAN_EXPORTER.finished_spans.map(&:name)).to include("verification.run", "document.extract")
    expect(exported).to include("/v1/persons/:id/roles")
    identifying.each { expect(exported).not_to include(it) }
  end
end
