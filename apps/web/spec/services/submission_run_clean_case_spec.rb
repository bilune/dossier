require "rails_helper"

# The `pampa_sur_complete` scenario of fixtures/synthetic/manifest.json with clean sources: every
# document in order, an attorney with banking powers as applicant, the customer's identity
# verification and bank account titularity, and no screening hit.
RSpec.describe SubmissionRun do
  let(:manifest) { JSON.parse(Rails.configuration.x.repository_root.join("fixtures/synthetic/manifest.json").read) }
  let(:scenario) do
    manifest.fetch("scenarios").find { it["name"] == "pampa_sur_complete" }
  end
  let(:company) { scenario.fetch("company") }
  let(:applicant) { scenario.fetch("applicant_dni") }
  let(:submission) do
    create(:submission, tax_id: company,
                        declared_beneficial_owners: [ { "name" => "JUAN CARLOS PEREYRA", "dni" => "90000001" },
                                                      { "name" => "MARIA LAURA GOMEZ", "dni" => "90000002" } ],
                        applicant: { "dni" => applicant, "name" => "PABLO MARTIN ROLDAN" },
                        identity_verification: { "result" => "match", "dni" => applicant, "vendor" => "idv-sim" },
                        bank_account: { "titular_cuit" => company, "result" => "match" })
  end

  def check(code) = CheckRun.find_by!(submission:, check_code: code)

  def screening_tasks(capability) = ConnectorTask.joins(:check_run).where(capability:, check_run: { submission_id: submission.id })

  def run(auto_approve:, except: [])
    policy = Dossier::CountryPack.for("ar").policy.with(auto_approve:)
    allow(Dossier::CountryPack.for("ar")).to receive(:policy).and_return(policy)
    described_class.start!(submission, auto_approve_enabled: true)
    complete_task(tax_status_task(submission), outcome: "ok", status: "active")
    registration = ConnectorTask.find_by!(capability: "entity.registration", status: "pending")
    complete_task(registration, outcome: "ok", facts: { "entity.legal_name" => "PAMPA SUR LOGISTICA S.R.L.", "entity.type" => "SOCIEDAD DE RESPONSABILIDAD LIMITADA" })
    yield if block_given?
    complete_other_tasks
    # The clock is frozen: status events are ordered by time, so time must pass between them.
    travel 1.second
    ConnectorResultsJob.perform_now
  end

  # The documents are valid on the dataset's date, not on any day the suite runs.
  before do
    travel_to(Time.zone.parse(manifest.fetch("as_of")).change(hour: 12))
    scenario.fetch("documents").each do |name|
      extraction = label_extraction(name)
      create(:document, :extracted, submission:, document_type: extraction.fetch("document_type"), content: name, extraction:)
    end
  end

  it "approves the clean case when the policy enables auto-approve", :aggregate_failures do
    run(auto_approve: true)

    expect(%w[applicant_authorization control_proof ownership watchlists].map { check(it).outcome }).to all(eq("pass"))
    expect(submission.reload.status).to eq("approved")
  end

  it "leaves the clean case to review when auto-approve is off", :aggregate_failures do
    run(auto_approve: false)

    expect(submission.reload.status).to eq("needs_review")
    expect(Decision.sole.blockers).to eq([ "auto_approve_disabled" ])
  end

  it "screens the company's name and every person of the case", :aggregate_failures do
    run(auto_approve: false)

    people = [ [ "PABLO MARTIN ROLDAN", applicant ], %w[JUAN\ CARLOS\ PEREYRA 90000001], %w[MARIA\ LAURA\ GOMEZ 90000002] ]
    expect(screening_tasks("screening.pep").map(&:identifiers)).to match_array(people.map { |name, dni| [ [ "person.name", name ], [ "ar.dni", dni ] ] })
    expect(screening_tasks("screening.adverse_media").count).to eq(3)
    expect(screening_tasks("screening.sanctions").map { it.identifiers.sole })
      .to contain_exactly([ "entity.name", "PAMPA SUR LOGISTICA S.R.L." ], *people.map { [ "person.name", it.first ] })
  end

  it "asks IGJ only about an applicant who must be corroborated as an officer", :aggregate_failures do
    run(auto_approve: false)
    expect(ConnectorTask.where(capability: "person.roles")).to be_empty

    other = create(:submission, tenant: submission.tenant, tax_id: company, applicant: { "dni" => "90000001", "name" => "JUAN CARLOS PEREYRA" })
    submission.documents.each { create(:document, :extracted, submission: other, document_type: it.document_type, extraction: it.extraction) }
    described_class.start!(other)
    expect(ConnectorTask.where(capability: "person.roles").map(&:identifiers)).to eq([ [ [ "ar.dni", "90000001" ] ] ] * 2)
  end

  it "screens a person under every name the case gives, and asks each question once", :aggregate_failures do
    submission.update!(applicant: { "dni" => applicant, "name" => "PABLO ROLDAN" },
                       declared_beneficial_owners: [ { "name" => "JUAN CARLOS PEREYRA", "dni" => "90000001" },
                                                     { "name" => "MARIA LAURA GOMEZ", "dni" => "90000002" },
                                                     { "name" => "JUAN CARLOS PEREYRA", "dni" => "90000099" } ])
    run(auto_approve: false)

    names = screening_tasks("screening.sanctions").map { it.identifiers.sole.last }
    expect(names.tally).to include("PABLO ROLDAN" => 1, "PABLO MARTIN ROLDAN" => 1, "JUAN CARLOS PEREYRA" => 1)
    expect(screening_tasks("screening.pep").count).to eq(5)
  end

  # Without the poder the case asks for it, while the company's sanctions screening is down.
  def run_without_poder_during_screening_outage
    poder = submission.documents.find_by!(document_type: "poder")
    extraction = poder.extraction
    poder.destroy!
    run(auto_approve: false) do
      entity = screening_tasks("screening.sanctions").find { it.identifiers.sole.first == "entity.name" }
      complete_task(entity, outcome: "unavailable")
    end
    extraction
  end

  def fire_watchlists_recheck
    travel_to(check("watchlists").next_run_at + 1.second)
    TimersJob.perform_now
    check("watchlists").current_tasks.to_a
  end

  it "screens from the answered documents when an RFI answer arrives during a re-check", :aggregate_failures do
    poder = run_without_poder_during_screening_outage
    expect(submission.reload.status).to eq("pending_rfi")
    stale = fire_watchlists_recheck
    expect(stale.map(&:capability)).to include("screening.pep")

    answer = create(:document, :extracted, submission:, document_type: "poder", extraction: poder)
    described_class.answer_rfi!(submission, [ answer.public_id ])
    expect(check("watchlists")).to have_attributes(state: "running", attempt: 3)

    stale.select { it.capability == "screening.pep" }.each { complete_task(it, outcome: "ok", facts: { "screening.pep_hits" => 1 }) }
    complete_other_tasks
    ConnectorResultsJob.perform_now
    expect(check("watchlists")).to have_attributes(state: "completed", attempt: 3, outcome: "pass")
  end

  it "warns and sends the case to review when an officer is a PEP", :aggregate_failures do
    run(auto_approve: true) do
      task = screening_tasks("screening.pep").find { it.identifiers.first == [ "person.name", "JUAN CARLOS PEREYRA" ] }
      complete_task(task, outcome: "ok", facts: { "screening.pep_hits" => 1 })
    end

    expect(check("watchlists")).to have_attributes(outcome: "warn", reason_code: "pep_match")
    expect(submission.reload.status).to eq("needs_review")
  end
end
