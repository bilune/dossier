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
    policy = Legajo::CountryPack.for("ar").policy.with(auto_approve:)
    allow(Legajo::CountryPack.for("ar")).to receive(:policy).and_return(policy)
    described_class.start!(submission)
    complete_task(tax_status_task(submission), outcome: "ok", status: "active")
    registration = ConnectorTask.find_by!(capability: "entity.registration", status: "pending")
    complete_task(registration, outcome: "ok", facts: { "entity.legal_name" => "PAMPA SUR LOGISTICA S.R.L.", "entity.type" => "SOCIEDAD DE RESPONSABILIDAD LIMITADA" })
    yield if block_given?
    complete_other_tasks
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

  it "does not ask IGJ about an applicant who acts as attorney" do
    run(auto_approve: false)
    expect(ConnectorTask.where(capability: "person.roles")).to be_empty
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

  it "warns and sends the case to review when an officer is a PEP", :aggregate_failures do
    run(auto_approve: true) do
      task = screening_tasks("screening.pep").find { it.identifiers.first == [ "person.name", "JUAN CARLOS PEREYRA" ] }
      complete_task(task, outcome: "ok", facts: { "screening.pep_hits" => 1 })
    end

    expect(check("watchlists")).to have_attributes(outcome: "warn", reason_code: "pep_match")
    expect(submission.reload.status).to eq("needs_review")
  end
end
