require "rails_helper"

RSpec.describe "/v1/persons" do
  let(:tenant) { create(:tenant) }
  let(:headers) { api_headers(tenant) }

  def tenant_document(name, of: tenant)
    submission = create(:submission, tenant: of, tax_id: name.match?(/\A\d{11}/) ? name[0, 11] : "30799900013")
    extraction = label_extraction(name)
    DocumentFacts.record!(create(:document, :extracted, submission:, document_type: extraction.fetch("document_type"), extraction:), submission)
  end

  def igj_role(dni, cuit, name, roles)
    fact = Fact.create!(subject: "ar.dni:#{dni}", field: "person.role", value: { "company_cuit" => cuit, "company_name" => name, "roles" => roles },
                        scope: "public", source: "ar_igj", confidence: 1, observed_at: Time.current, recorded_at: Time.current)
    EntityResolver.resolve!([ fact ])
  end

  it "returns a person's profile, also through their CUIL", :aggregate_failures do
    tenant_document("dni-90000001")
    get "/v1/persons/ar.dni:90000001", headers: headers

    assert_response_schema_confirm(200)
    expect(response.parsed_body).to include("id" => "ar.dni:90000001", "type" => "person")

    get "/v1/persons/ar.cuil:20900000015", headers: headers
    expect(response.parsed_body["id"]).to eq("ar.dni:90000001")
  end

  it "lists the companies where the person holds a role, a share or a power", :aggregate_failures do
    tenant_document("30799900013-acta")
    tenant_document("30799900013-registro")
    tenant_document("30799900013-constancia")
    igj_role("90000001", "30799900021", "RIO CLARO ALIMENTOS S.A.", [ "DIRECTOR TITULAR" ])
    get "/v1/persons/ar.dni:90000001/roles", headers: headers

    assert_response_schema_confirm(200)
    roles = response.parsed_body["data"].map { [ it.dig("company", "id"), it["kind"], it["role"], it["percentage"] ] }
    expect(roles).to contain_exactly([ "ar.cuit:30799900013", "officer", "SOCIO GERENTE", nil ], [ "ar.cuit:30799900013", "owner", nil, 60.0 ],
                                     [ "ar.cuit:30799900021", "officer", "DIRECTOR TITULAR", nil ])
    names = response.parsed_body["data"].to_h { [ it.dig("company", "id"), it.dig("company", "name") ] }
    expect(names).to eq("ar.cuit:30799900013" => "PAMPA SUR LOGISTICA S.R.L.", "ar.cuit:30799900021" => "RIO CLARO ALIMENTOS S.A.")
  end

  it "keeps each person's IGJ answer independent, and lets a newer one drop a company", :aggregate_failures do
    igj_role("90000001", "30799900021", "RIO CLARO ALIMENTOS S.A.", [ "DIRECTOR TITULAR" ])
    igj_role("90000006", "30799900021", "RIO CLARO ALIMENTOS S.A.", [ "PRESIDENTE" ])
    get "/v1/entities/ar.cuit:30799900021/relationships", headers: headers
    expect(response.parsed_body["data"].map { it.dig("holder", "id") }).to contain_exactly("ar.dni:90000001", "ar.dni:90000006")

    travel 1.minute
    igj_role("90000001", "30799900072", "ANDES MINERA DEL SUR S.A.", [ "DIRECTOR TITULAR" ])
    get "/v1/entities/ar.cuit:30799900021/relationships", headers: headers
    expect(response.parsed_body["data"].map { it.dig("holder", "id") }).to eq([ "ar.dni:90000006" ])
  end

  it "names a company from the person's IGJ lookup when IGJ also lists the appointment as an officer" do
    officer = Fact.create!(subject: "ar.cuit:30799900021", field: "entity.officer", scope: "public", source: "ar_igj", confidence: 1,
                           value: { "dni" => "90000001", "name" => "JUAN CARLOS PEREYRA", "role" => "DIRECTOR TITULAR" },
                           observed_at: Time.current, recorded_at: Time.current)
    EntityResolver.resolve!([ officer ])
    igj_role("90000001", "30799900021", "RIO CLARO ALIMENTOS S.A.", [ "DIRECTOR TITULAR" ])
    get "/v1/persons/ar.dni:90000001/roles", headers: headers

    expect(response.parsed_body["data"].map { [ it.dig("company", "name"), it["role"] ] }).to eq([ [ "RIO CLARO ALIMENTOS S.A.", "DIRECTOR TITULAR" ] ])
  end

  it "shows another tenant only the public roles", :aggregate_failures do
    tenant_document("30799900013-acta")
    igj_role("90000001", "30799900021", "RIO CLARO ALIMENTOS S.A.", [ "DIRECTOR TITULAR" ])
    get "/v1/persons/ar.dni:90000001/roles", headers: api_headers(create(:tenant))

    expect(response.parsed_body["data"].map { it.dig("company", "id") }).to eq([ "ar.cuit:30799900021" ])
  end

  it "answers 404 for a person only another tenant knows" do
    tenant_document("30799900013-acta", of: create(:tenant))
    get "/v1/persons/ar.dni:90000001", headers: headers

    expect(response).to have_http_status(:not_found)
  end
end
