require "rails_helper"

RSpec.describe Derivations::ApplicantAuthorization do
  def case_for(company, applicant_dni, documents, reference_date: Date.new(2026, 12, 1))
    submission = create(:submission, tax_id: company, reference_date:, applicant: applicant_dni && { "dni" => applicant_dni, "name" => "X" })
    documents.each do |name|
      extraction = label_extraction(name)
      create(:document, :extracted, submission:, document_type: extraction.fetch("document_type"), extraction:)
    end
    submission
  end

  def outcome(submission, inputs: {}) = derived_outcome("applicant_authorization", submission, inputs:)

  let(:pampa) { %w[30799900013-estatuto 30799900013-acta 30799900013-poder] }

  it "passes an attorney under a poder in force with banking powers signed by a manager in office" do
    expect(outcome(case_for("30799900013", "90000007", pampa))).to eq([ "pass" ])
  end

  it "passes an IGJ-corroborated manager in force in CABA, and warns while IGJ does not list them" do
    submission = case_for("30799900013", "90000001", pampa)

    expect(outcome(submission, inputs: igj_roles("30799900013", "SOCIO GERENTE"))).to eq([ "pass" ])
    expect(outcome(submission, inputs: igj_roles("30799900021", "DIRECTOR TITULAR"))).to eq(%w[warn officer_not_in_registry])
  end

  it "passes a president outside IGJ without corroboration" do
    andes = %w[30799900072-estatuto 30799900072-acta 30799900072-poder]
    expect(outcome(case_for("30799900072", "90000002", andes))).to eq([ "pass" ])
  end

  it "passes an attorney under an open-ended poder" do
    andes = %w[30799900072-estatuto 30799900072-acta 30799900072-poder]
    expect(outcome(case_for("30799900072", "90000007", andes))).to eq([ "pass" ])
  end

  it "warns when the applicant's mandate expired" do
    talleres = %w[30799900048-estatuto 30799900048-acta]
    expect(outcome(case_for("30799900048", "90000008", talleres))).to eq(%w[warn mandate_expired])
  end

  it "fails an alternate officer without a poder" do
    talleres = %w[30799900048-estatuto 30799900048-acta]
    expect(outcome(case_for("30799900048", "90000007", talleres))).to eq(%w[fail no_authority])
  end

  it "warns on an expired poder" do
    rio_claro = %w[30799900021-estatuto 30799900021-acta 30799900021-poder]
    expect(outcome(case_for("30799900021", "90000004", rio_claro))).to eq(%w[warn poder_expired])
  end

  it "warns on a poder without sufficient powers or signed by someone who was not an officer", :aggregate_failures do
    submission = case_for("30799900013", "90000007", %w[30799900013-estatuto 30799900013-acta])
    poder = label_extraction("30799900013-poder")
    poder["lists"]["powers"] = [ { "power" => grounded("judicial") } ]
    document = create(:document, :extracted, submission:, document_type: "poder", extraction: poder)
    expect(outcome(submission)).to eq(%w[warn poder_insufficient_powers])

    poder = label_extraction("30799900013-poder")
    poder["fields"]["signed_by"] = grounded("ANA BELEN QUIROGA")
    document.update!(superseded_at: Time.current)
    create(:document, :extracted, submission:, document_type: "poder", extraction: poder)
    expect(outcome(submission)).to eq(%w[warn poder_grantor_unverified])
  end

  it "warns when the poder's term could not be read" do
    submission = case_for("30799900013", "90000007", %w[30799900013-estatuto 30799900013-acta])
    poder = label_extraction("30799900013-poder")
    poder["fields"]["valid_until"] = rejected_field
    create(:document, :extracted, submission:, document_type: "poder", extraction: poder)

    expect(outcome(submission)).to eq(%w[warn poder_validity_unknown])
  end

  it "leaves the check unverified without an applicant" do
    expect(outcome(case_for("30799900013", nil, pampa))).to eq(%w[unverified applicant_unknown])
  end
end
