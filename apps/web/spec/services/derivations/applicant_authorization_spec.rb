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

  let(:pampa) { %w[30799900013-constancia 30799900013-estatuto 30799900013-acta 30799900013-poder] }

  it "passes an attorney under a poder in force with banking powers signed by a manager in office" do
    expect(outcome(case_for("30799900013", "90000007", pampa))).to eq([ "pass" ])
  end

  it "passes an IGJ-corroborated manager in force in CABA, and warns while IGJ does not list them" do
    submission = case_for("30799900013", "90000001", pampa)

    expect(outcome(submission, inputs: igj_roles("30799900013", "SOCIO GERENTE"))).to eq([ "pass" ])
    expect(outcome(submission, inputs: igj_roles("30799900021", "DIRECTOR TITULAR"))).to eq(%w[warn officer_not_in_registry])
  end

  it "passes a president outside IGJ without corroboration" do
    andes = %w[30799900072-constancia 30799900072-estatuto 30799900072-acta 30799900072-poder]
    expect(outcome(case_for("30799900072", "90000002", andes))).to eq([ "pass" ])
  end

  it "passes an attorney under an open-ended poder" do
    andes = %w[30799900072-constancia 30799900072-estatuto 30799900072-acta 30799900072-poder]
    expect(outcome(case_for("30799900072", "90000007", andes))).to eq([ "pass" ])
  end

  it "warns when the applicant's mandate expired" do
    talleres = %w[30799900048-constancia 30799900048-estatuto 30799900048-acta]
    expect(outcome(case_for("30799900048", "90000008", talleres))).to eq(%w[warn mandate_expired])
  end

  it "fails an alternate officer without a poder" do
    talleres = %w[30799900048-constancia 30799900048-estatuto 30799900048-acta]
    expect(outcome(case_for("30799900048", "90000007", talleres))).to eq(%w[fail no_authority])
  end

  it "warns on an expired poder" do
    rio_claro = %w[30799900021-constancia 30799900021-estatuto 30799900021-acta 30799900021-poder]
    expect(outcome(case_for("30799900021", "90000004", rio_claro))).to eq(%w[warn poder_expired])
  end

  it "warns on a poder without sufficient powers or signed by someone who was not an officer", :aggregate_failures do
    submission = case_for("30799900013", "90000007", %w[30799900013-constancia 30799900013-estatuto 30799900013-acta])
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
    submission = case_for("30799900013", "90000007", %w[30799900013-constancia 30799900013-estatuto 30799900013-acta])
    poder = label_extraction("30799900013-poder")
    poder["fields"]["valid_until"] = rejected_field
    create(:document, :extracted, submission:, document_type: "poder", extraction: poder)

    expect(outcome(submission)).to eq(%w[warn poder_validity_unknown])
  end

  it "does not use an acta of another company" do
    submission = case_for("30799900072", "90000001", %w[30799900072-constancia 30799900072-estatuto 30799900013-acta])
    expect(outcome(submission)).to eq(%w[warn acta_company_mismatch])
  end

  it "does not take a company whose name only contains the company's for the company", :aggregate_failures do
    submission = case_for("30799900013", "90000001", %w[30799900013-constancia 30799900013-estatuto])
    acta = label_extraction("30799900013-acta")
    acta["fields"]["legal_name"] = grounded("PAMPA SUR S.A.")
    create(:document, :extracted, submission:, document_type: "acta_designacion_autoridades", extraction: acta)

    expect(outcome(submission, inputs: igj_roles("30799900013", "SOCIO GERENTE"))).to eq(%w[warn acta_company_mismatch])
  end

  it "does not bind the company's name to a constancia of another CUIT" do
    submission = case_for("30799900013", "90000002", %w[30799900072-constancia 30799900072-estatuto 30799900072-acta])
    expect(outcome(submission)).to eq(%w[warn company_name_unknown])
  end

  it "reads an end date before the reference date as expired even without a start date" do
    submission = case_for("30799900048", "90000008", %w[30799900048-constancia 30799900048-estatuto])
    acta = label_extraction("30799900048-acta")
    acta["lists"]["officers"][0]["mandate_start"] = rejected_field
    create(:document, :extracted, submission:, document_type: "acta_designacion_autoridades", extraction: acta)

    expect(outcome(submission)).to eq(%w[warn mandate_expired])
  end

  it "asks IGJ when the estatuto names no registry, and reads the abbreviation as IGJ", :aggregate_failures do
    submission = case_for("30799900013", "90000001", %w[30799900013-constancia 30799900013-acta])
    estatuto = label_extraction("30799900013-estatuto")
    estatuto["fields"].merge!("registry" => rejected_field, "jurisdiction" => rejected_field)
    document = create(:document, :extracted, submission:, document_type: "estatuto", extraction: estatuto)
    expect(outcome(submission)).to eq(%w[warn officer_not_in_registry])

    estatuto["fields"].merge!("registry" => grounded("IGJ"), "jurisdiction" => grounded("Provincia de Mendoza"))
    document.update!(extraction: estatuto)
    expect(derive("applicant_authorization", submission)["registry"]).to eq("igj")
  end

  it "tells an expired mandate from one whose dates could not be read or that has not started", :aggregate_failures do
    submission = case_for("30799900013", "90000001", %w[30799900013-constancia 30799900013-estatuto])
    acta = label_extraction("30799900013-acta")
    acta["lists"]["officers"][0]["mandate_end"] = rejected_field
    document = create(:document, :extracted, submission:, document_type: "acta_designacion_autoridades", extraction: acta)
    expect(outcome(submission)).to eq(%w[warn mandate_unverified])

    acta["lists"]["officers"][0].merge!("mandate_start" => grounded("2027-01-01"), "mandate_end" => grounded("2030-01-01"))
    document.update!(extraction: acta)
    expect(outcome(submission)).to eq(%w[warn mandate_unverified])
  end

  it "does not accept a poder granted after the reference date" do
    submission = case_for("30799900013", "90000007", %w[30799900013-constancia 30799900013-estatuto 30799900013-acta])
    poder = label_extraction("30799900013-poder")
    poder["fields"]["granted_on"] = grounded("2027-01-01")
    create(:document, :extracted, submission:, document_type: "poder", extraction: poder)

    expect(outcome(submission)).to eq(%w[warn poder_validity_unknown])
  end

  it "needs the poder's grantor to be the company", :aggregate_failures do
    submission = case_for("30799900013", "90000007", %w[30799900013-constancia 30799900013-estatuto 30799900013-acta])
    poder = label_extraction("30799900013-poder")
    poder["fields"].merge!("grantor_cuit" => rejected_field, "grantor" => grounded("ANDES MINERA DEL SUR S.A."))
    document = create(:document, :extracted, submission:, document_type: "poder", extraction: poder)
    expect(outcome(submission)).to eq(%w[warn poder_grantor_unverified])

    poder["fields"]["grantor"] = grounded("PAMPA SUR LOGISTICA S.R.L.")
    document.update!(extraction: poder)
    expect(outcome(submission)).to eq([ "pass" ])
  end

  it "leaves the check unverified without an applicant" do
    expect(outcome(case_for("30799900013", nil, pampa))).to eq(%w[unverified applicant_unknown])
  end
end
