require "rails_helper"

# The `arca_outage_recovers` scenario of fixtures/synthetic/manifest.json: the complete case while the
# ARCA constancia service fails, then recovers. The worker and the document pipeline are simulated
# with the outcomes they give for this scenario.
RSpec.describe SubmissionRun do
  let(:scenario) do
    manifest = JSON.parse(Rails.configuration.x.repository_root.join("fixtures/synthetic/manifest.json").read)
    manifest.fetch("scenarios").find { it["name"] == "arca_outage_recovers" }
  end
  let(:types) { { "constancia" => "constancia_inscripcion_arca", "acta" => "acta_designacion_autoridades", "registro" => "registro_acciones" } }
  let(:submission) { create(:submission, tax_id: scenario.fetch("company")) }
  let(:business_existence) { CheckRun.find_by!(submission:, check_code: "business_existence") }

  def document_type(id) = id.start_with?("dni-") ? "dni" : types.fetch(id.split("-").last, id.split("-").last)

  def statuses = OutboxEvent.where(event_type: "submission.status_updated").order(:created_at).map { it.payload.dig("data", "submission", "status") }

  def run_during_outage
    described_class.start!(submission)
    complete_task(tax_status_task(submission), outcome: "unavailable")
    complete_other_tasks
    ConnectorResultsJob.perform_now
  end

  def recheck_after_recovery
    travel_to(business_existence.next_run_at + 1.second)
    TimersJob.perform_now
    complete_task(tax_status_task(submission), outcome: "ok", status: "active")
    ConnectorResultsJob.perform_now
  end

  before do
    scenario.fetch("documents").each { create(:document, :extracted, submission:, document_type: document_type(it), content: it) }
  end

  it "goes to review with a re-check while ARCA is down in scenario arca_outage_recovers", :aggregate_failures do
    run_during_outage

    expect(scenario.fetch("inject")).to eq([ { "count" => 3, "failure" => "unavailable", "service" => "constancia" } ])
    expect(submission.reload.status).to eq("needs_review")
    expect(business_existence).to have_attributes(outcome: "unverified", reason_code: "source_unavailable", next_run_at: be_present)
    expect(CheckRun.where(submission:).where.not(check_code: "business_existence").pluck(:outcome)).to all(eq("pass").or(eq("warn")))
  end

  it "passes the check on the re-check once ARCA recovers in scenario arca_outage_recovers", :aggregate_failures do
    run_during_outage
    recheck_after_recovery

    expect(business_existence.reload).to have_attributes(state: "completed", outcome: "pass", attempt: 2, next_run_at: nil)
    expect(submission.reload.status).to eq("needs_review")
    expect(statuses).to eq(%w[processing needs_review])
  end
end
