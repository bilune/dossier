require "rails_helper"

# c4.md §7.1 and ADR 0009: one trace per submission, and nothing identifying in what is exported.
RSpec.describe "Submission tracing" do
  let(:tenant) { create(:tenant) }
  let(:headers) { api_headers(tenant) }
  let(:submission) { create(:submission, tenant:) }
  let(:acta) { label_extraction("30799900013-acta") }
  let!(:document) { create(:document, :extracted, submission:, status: "pending", document_type: "acta_designacion_autoridades", extraction: acta) }
  let(:docpipe_traces) { [] }

  # Values that must never be exported: the company's CUIT, its officers' DNIs and names.
  let(:identifying) { [ "30799900013", "30-79990001-3", "90000001", "90000002", "PEREYRA", "GOMEZ" ] }

  def answer_extraction
    stub_request(:post, %r{\Ahttp://localhost:8091/documents/(validate|extract)}).to_return do |request|
      docpipe_traces << request.headers["Traceparent"]
      validated = build(:document, :extracted, document_type: document.document_type, content: document.content)
      body = request.uri.path.end_with?("validate") ? validated.validation : acta
      { status: 200, body: body.to_json }
    end
  end

  def trace_id(traceparent) = traceparent.to_s.split("-")[1]

  def exported_text = SPAN_EXPORTER.finished_spans.map { [ it.name, it.attributes, it.events&.map(&:attributes) ].to_json }.join("\n")

  it "joins the run, document extraction, connector work, re-checks and review into one trace", :aggregate_failures do
    post "/v1/submissions/#{submission.public_id}/run", headers: headers
    run_trace = trace_id(submission.reload.trace_context["traceparent"])
    answer_extraction
    DocumentExtractionJob.perform_now
    complete_task(tax_status_task(submission), outcome: "unavailable")
    ConnectorResultsJob.perform_now
    check_run = submission.check_runs.find_by!(check_code: "business_existence")
    SubmissionRun.recheck!(submission, check_run)

    spans = SPAN_EXPORTER.finished_spans.group_by(&:name)
    expect(spans.fetch("verification.run").sole.hex_trace_id).to eq(run_trace)
    expect(docpipe_traces.map { trace_id(it) }).to eq([ run_trace, run_trace ])
    %w[document.extract connector_task.collect verification.recheck].each do |name|
      expect(spans.fetch(name).map(&:hex_trace_id)).to all(eq(run_trace))
    end
    expect(ConnectorTask.pluck(:trace_context).map { trace_id(it["traceparent"]) }).to all(eq(run_trace))
  end

  it "exports no CUIT, DNI or name from a case's run or from a query that names them", :aggregate_failures do
    post "/v1/submissions/#{submission.public_id}/run", headers: headers
    answer_extraction
    DocumentExtractionJob.perform_now
    get "/v1/entities/ar.cuit:30799900013/relationships?kind=officer", headers: headers
    get "/v1/persons/ar.dni:90000001/roles?name=JUAN+CARLOS+PEREYRA", headers: headers

    expect(SPAN_EXPORTER.finished_spans.map(&:name)).to include("verification.run", "document.extract")
    expect(SPAN_EXPORTER.finished_spans.flat_map { it.attributes.to_h.keys }).to include("http.target").or include("url.path")
    identifying.each { expect(exported_text).not_to include(it) }
  end
end
