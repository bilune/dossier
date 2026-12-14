require "rails_helper"

RSpec.describe "GET /v1/submissions/{id}/report" do
  let(:tenant) { create(:tenant) }
  let(:submission) { review_case(create(:submission, tenant:)) }

  def public_fact(field, value, source: "ar_rns")
    fact = Fact.create!(subject: "ar.cuit:30799900013", field:, value:, scope: "public", source:, confidence: 1,
                        observed_at: Time.zone.parse("2026-12-10T10:00:00Z"), recorded_at: Time.current, snapshot_sha256: nil)
    EntityResolver.resolve!([ fact ])
  end

  def record_documents(*names)
    names.each do |name|
      extraction = label_extraction(name)
      document = create(:document, :extracted, submission:, document_type: extraction.fetch("document_type"), extraction:)
      DocumentFacts.record!(document, submission)
    end
  end

  def report(as: tenant)
    get "/v1/submissions/#{submission.public_id}/report", headers: api_headers(as)
    response.body
  end

  it "reports the verified company data, people, checks and history with sources and times", :aggregate_failures do
    public_fact("entity.status", "active", source: "ar_arca_ci")
    record_documents("30799900013-constancia", "30799900013-acta")
    Review.record!(submission, action: "approve", reason: "Llamado a la empresa", reviewer: "Ana", channel: "api")
    body = report

    expect(response.media_type).to eq("text/html")
    assert_response_schema_confirm(200)
    expect(body).to include("Informe de verificación de persona jurídica", "PAMPA SUR LOGISTICA S.R.L.", "Denominación",
                            "ARCA, constancia de inscripción · 10/12/2026 10:00 UTC", "Documento: constancia de inscripción",
                            "Autoridades", "JUAN CARLOS PEREYRA", "SOCIO GERENTE", "Existencia y estado fiscal en ARCA",
                            "Verificado", "No superado", "Revisión de Ana (api): aprobó. Motivo: Llamado a la empresa",
                            "Estado: Aprobado", "ar/rules@0.3")
  end

  it "leaves out a field whose sources disagree and names it", :aggregate_failures do
    public_fact("entity.registration_number", "1844201")
    public_fact("entity.registration_number", "9999999", source: "ar_igj")
    body = report

    expect(body).to include("Datos excluidos porque sus fuentes no coinciden: Número de inscripción")
    expect(body).not_to include("1844201", "9999999")
  end

  it "answers 409 before a decision and 404 for another tenant", :aggregate_failures do
    undecided = create(:submission, tenant:)
    get "/v1/submissions/#{undecided.public_id}/report", headers: api_headers(tenant)
    assert_response_schema_confirm(409)
    expect(response.parsed_body.dig("error", "code")).to eq("not_decided")

    report(as: create(:tenant))
    expect(response).to have_http_status(:not_found)
  end
end
