require "rails_helper"

RSpec.describe "GET /v1/submissions/{id}/report" do
  let(:tenant) { create(:tenant) }
  let(:submission) { review_case(create(:submission, tenant:)) }

  let(:snapshot) do
    SourceSnapshot.create!(sha256: "ab" * 32, connector: "ar_arca_ci", connector_version: "1.0.0", operation: "getPersona",
                           content_type: "application/xml", blob_key: "ar_arca_ci/ab", fetched_at: Time.current, recorded_at: Time.current)
  end

  def public_fact(field, value, source: "ar_rns", subject: "ar.cuit:30799900013")
    fact = Fact.create!(subject:, field:, value:, scope: "public", source:, confidence: 1, recorded_at: Time.current,
                        observed_at: Time.zone.parse("2026-12-10T10:00:00Z"), snapshot_sha256: snapshot.sha256)
    EntityResolver.resolve!([ fact ])
    fact
  end

  def record_document(name, settled_at: Time.zone.parse("2026-12-11T09:30:00Z"))
    extraction = label_extraction(name)
    document = create(:document, :extracted, submission:, document_type: extraction.fetch("document_type"), extraction:,
                                             created_at: Time.zone.parse("2026-12-01T08:00:00Z"), settled_at:)
    DocumentFacts.record!(document, submission)
    document
  end

  def completed_check(code, outcome, evidence:, signals: {})
    CheckRun.create!(tenant_id: tenant.id, submission:, check_code: code, state: "completed", outcome:,
                     evidence_refs: evidence, evaluated_inputs: { "signals" => signals })
  end

  def report(as: tenant)
    get "/v1/submissions/#{submission.public_id}/report", headers: api_headers(as)
    Nokogiri::HTML(response.body)
  end

  def row(page, text) = page.xpath("//tr[td[contains(normalize-space(.), '#{text}')]]").first&.text&.squish

  it "reports verified data, people and decisions with sources and times", :aggregate_failures do
    public_fact("entity.status", "active", source: "ar_arca_ci")
    %w[constancia acta].each { record_document("30799900013-#{it}") }
    completed_check("applicant_authorization", "pass", evidence: [], signals: { "acta" => "matches" })
    Review.record!(submission, action: "approve", reason: "Llamado a la empresa", reviewer: "Ana", channel: "api")
    page = report

    expect(response.media_type).to eq("text/html")
    assert_response_schema_confirm(200)
    expect(row(page, "Estado en ARCA")).to include("Activa", "ARCA, constancia de inscripción · 10/12/2026 10:00 UTC",
                                                    "SHA-256 abababababababab")
    expect(row(page, "Denominación")).to include("PAMPA SUR LOGISTICA S.R.L.", "Documento: constancia de inscripción · 11/12/2026 09:30 UTC", "p. 1")
    expect(row(page, "JUAN CARLOS PEREYRA")).to include("SOCIO GERENTE", "Documento: acta de designación")
    expect(page.text).to include("Revisión de Ana (api): aprobó. Motivo: Llamado a la empresa", "Estado: Aprobado", "ar/rules@0.3")
  end

  it "cites each check's evidence and lists beneficial owners only when ownership passed", :aggregate_failures do
    registro = record_document("30799900013-registro")
    fact = public_fact("credit.status", "normal", source: "ar_bcra_cdeu")
    owners = [ { "name" => "JUAN CARLOS PEREYRA", "dni" => "90000001", "percentage" => 60 } ]
    completed_check("ownership", "pass", evidence: [ { "document_id" => registro.public_id } ], signals: { "beneficial_owners" => owners })
    completed_check("credit_signal", "pass", evidence: [ { "fact_id" => fact.id } ])
    page = report

    expect(row(page, "DNI 90000001")).to include("60%", "Documento: registro de acciones", registro.public_id)
    expect(row(page, "Situación crediticia (BCRA)")).to include("Verificado", "BCRA, Central de Deudores", "SHA-256 abababababababab")

    submission.check_runs.find_by!(check_code: "ownership").update!(outcome: "warn")
    expect(report.text).to include("La identificación de beneficiarios finales no está verificada.")
  end

  it "reports a corporate owner's people with their effective share" do
    submission.update!(tax_id: "30799900021")
    record_document("30799900021-registro")
    other = create(:submission, tenant:, tax_id: "30799900072")
    extraction = label_extraction("30799900072-registro")
    DocumentFacts.record!(create(:document, :extracted, submission: other, document_type: "registro_acciones", extraction:), other)
    completed_check("ownership", "pass", evidence: [])
    rows = report.xpath("//tr[td[contains(., 'indirecto a través de ar.cuit:30799900072')]]").map { it.text.squish }

    expect(rows).to contain_exactly(a_string_matching(/70% del capital · indirecto a través de ar\.cuit:30799900072, 24,5% efectivo/),
                                    a_string_matching(/30% del capital · indirecto a través de ar\.cuit:30799900072, 10,5% efectivo/))
    submission.check_runs.find_by!(check_code: "ownership").update!(outcome: "warn")
    expect(report.text).not_to include("indirecto a través de")
  end

  it "leaves out an acta the authorization check did not tie to the company" do
    record_document("30799900013-acta")

    expect(report.text).not_to include("JUAN CARLOS PEREYRA")
  end

  it "leaves out documents of other cases for the same company" do
    other = create(:submission, tenant:)
    extraction = label_extraction("30799900013-acta")
    DocumentFacts.record!(create(:document, :extracted, submission: other, document_type: "acta_designacion_autoridades", extraction:), other)
    completed_check("applicant_authorization", "pass", evidence: [], signals: { "acta" => "matches" })

    expect(report.text).not_to include("JUAN CARLOS PEREYRA")
  end

  it "leaves out conflicting fields, documents of another company and superseded debts", :aggregate_failures do
    public_fact("entity.registration_number", "1844201")
    public_fact("entity.registration_number", "9999999", source: "ar_igj")
    record_document("30799900013-acta")
    completed_check("applicant_authorization", "warn", evidence: [], signals: { "acta" => "mismatch" })
    public_fact("credit.status", "high_insolvency_risk", source: "ar_bcra_cdeu")
    public_fact("credit.reported", false, source: "ar_bcra_cdeu")
    page = report

    expect(page.text).to include("Datos excluidos porque sus fuentes no coinciden: Número de inscripción")
    expect(page.text).not_to include("1844201", "9999999", "JUAN CARLOS PEREYRA", "insolvencia")
    expect(row(page, "Informada en la Central de Deudores")).to include("No")
  end

  it "answers 409 before a decision and while processing again, and 404 for another tenant", :aggregate_failures do
    undecided = create(:submission, tenant:)
    get "/v1/submissions/#{undecided.public_id}/report", headers: api_headers(tenant)
    assert_response_schema_confirm(409)
    expect(response.parsed_body.dig("error", "code")).to eq("not_decided")

    [ -> { submission.update!(status: "processing") },
      -> { submission.update!(status: "needs_review") && submission.check_runs.first.update!(state: "running", outcome: nil) } ].each do |change|
      change.call
      expect(report && response).to have_http_status(:conflict)
    end

    report(as: create(:tenant))
    expect(response).to have_http_status(:not_found)
  end
end
