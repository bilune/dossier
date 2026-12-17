require "rails_helper"

# The `arca_outage_recovers` scenario of fixtures/synthetic/manifest.json: the complete case while the
# ARCA constancia service fails, then recovers. The worker and the document pipeline are simulated
# with the outcomes they give for this scenario.
RSpec.describe SubmissionRun do
  let(:manifest) { JSON.parse(Rails.configuration.x.repository_root.join("fixtures/synthetic/manifest.json").read) }
  let(:scenario) do
    manifest.fetch("scenarios").find { it["name"] == "arca_outage_recovers" }
  end
  let(:types) { { "constancia" => "constancia_inscripcion_arca", "acta" => "acta_designacion_autoridades", "registro" => "registro_acciones" } }
  let(:submission) do
    create(:submission, tax_id: scenario.fetch("company"),
                        declared_beneficial_owners: [ { "name" => "JUAN CARLOS PEREYRA", "dni" => "90000001" },
                                                      { "name" => "MARIA LAURA GOMEZ", "dni" => "90000002" } ],
                        applicant: { "dni" => scenario.fetch("applicant_dni"), "name" => "PABLO MARTIN ROLDAN" },
                        identity_verification: { "result" => "match", "dni" => scenario.fetch("applicant_dni") },
                        bank_account: { "titular_cuit" => scenario.fetch("company"), "result" => "match" })
  end
  let(:business_existence) { CheckRun.find_by!(submission:, check_code: "business_existence") }

  def document_type(id) = id.start_with?("dni-") ? "dni" : types.fetch(id.split("-").last, id.split("-").last)

  def statuses = OutboxEvent.where(event_type: "submission.status_updated").order(:created_at).map { it.payload.dig("data", "submission", "status") }

  def run_during_outage
    described_class.start!(submission)
    complete_task(tax_status_task(submission), outcome: "unavailable")
    complete_other_tasks
    # The clock is frozen: status events are ordered by time, so time must pass between them.
    travel 1.second
    ConnectorResultsJob.perform_now
  end

  def recheck_after_recovery
    travel_to(business_existence.next_run_at + 1.second)
    TimersJob.perform_now
    complete_task(tax_status_task(submission), outcome: "ok", status: "active")
    ConnectorResultsJob.perform_now
  end

  # The documents are valid on the dataset's date, not on any day the suite runs.
  before do
    travel_to(Time.zone.parse(manifest.fetch("as_of")).change(hour: 12))
    scenario.fetch("documents").each do
      create(:document, :extracted, submission:, document_type: document_type(it), content: it, extraction: label_extraction(it))
    end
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

  # Auto-approve also needs the registry's entity type.
  def run_approvable_case_during_outage
    policy = Dossier::CountryPack.for("ar").policy.with(auto_approve: true)
    allow(Dossier::CountryPack.for("ar")).to receive(:policy).and_return(policy)
    described_class.start!(submission, auto_approve_enabled: true)
    complete_task(tax_status_task(submission), outcome: "unavailable")
    registration = ConnectorTask.find_by!(capability: "entity.registration", status: "pending")
    complete_task(registration, outcome: "ok", facts: { "entity.legal_name" => "PAMPA SUR S.A.", "entity.type" => "SOCIEDAD ANONIMA" })
    complete_other_tasks
    travel 1.second
    ConnectorResultsJob.perform_now
  end

  it "auto-approves after the re-check when the policy allows it in scenario arca_outage_recovers", :aggregate_failures do
    run_approvable_case_during_outage
    recheck_after_recovery

    expect(submission.reload.status).to eq("approved")
    expect(statuses).to eq(%w[processing needs_review approved])
    expect(Decision.where(submission:).order(:created_at).pluck(:outcome)).to eq(%w[needs_review approved])
  end
end
