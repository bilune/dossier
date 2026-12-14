require "rails_helper"

RSpec.describe "/v1/entities" do
  let(:tenant) { create(:tenant) }
  let(:other_tenant) { create(:tenant) }
  let(:headers) { api_headers(tenant) }
  let(:company) { "ar.cuit:30799900013" }

  def public_fact(field, value, subject: company, source: "ar_arca_ci", observed_at: 1.day.ago)
    fact = Fact.create!(subject:, field:, value:, scope: "public", source:, confidence: 1, observed_at:, recorded_at: Time.current)
    EntityResolver.resolve!([ fact ])
    fact
  end

  def tenant_document(name, of: tenant, tax_id: "30799900013")
    submission = create(:submission, tenant: of, tax_id:)
    extraction = label_extraction(name)
    document = create(:document, :extracted, submission:, document_type: extraction.fetch("document_type"), extraction:)
    DocumentFacts.record!(document, submission)
    document
  end

  def get_json(path, as: headers)
    get path, headers: as
    response.parsed_body
  end

  describe "GET /v1/entities/{identifier}" do
    it "returns the profile with public facts and the tenant's own", :aggregate_failures do
      public_fact("entity.status", "active")
      tenant_document("30799900013-constancia")
      body = get_json("/v1/entities/#{company}")

      assert_response_schema_confirm(200)
      expect(body).to include("id" => company, "type" => "entity")
      fields = body["fields"].index_by { it["field"] }
      expect(fields["entity.status"]["values"].sole["sources"].sole["source"]).to eq("ar_arca_ci")
      expect(fields["entity.legal_name"]["value"]).to eq("PAMPA SUR LOGISTICA S.R.L.")
    end

    it "never shows another tenant's facts", :aggregate_failures do
      public_fact("entity.status", "active")
      tenant_document("30799900013-constancia", of: other_tenant)
      body = get_json("/v1/entities/#{company}")

      expect(response).to have_http_status(:ok)
      expect(body["fields"].pluck("field")).to eq([ "entity.status" ])
    end

    it "answers 404 for a company known only to another tenant, an unknown one or a malformed identifier", :aggregate_failures do
      tenant_document("30799900013-constancia", of: other_tenant)
      [ company, "ar.cuit:30799900021", "ar.cuit:123", "nonsense", "ar.dni:90000001" ].each do |identifier|
        get "/v1/entities/#{identifier}", headers: headers

        expect(response).to have_http_status(:not_found)
        assert_response_schema_confirm(404)
      end
    end
  end

  describe "GET /v1/entities/{identifier}/relationships" do
    before do
      tenant_document("30799900013-acta")
      tenant_document("30799900013-registro")
    end

    it "lists the current officers and owners", :aggregate_failures do
      body = get_json("/v1/entities/#{company}/relationships")

      assert_response_schema_confirm(200)
      owners = body["data"].select { it["kind"] == "owner" }
      expect(owners.map { [ it.dig("holder", "id"), it["percentage"], it["indirect_percentage"] ] })
        .to contain_exactly([ "ar.dni:90000001", 60.0, 60.0 ], [ "ar.dni:90000002", 40.0, 40.0 ])
      expect(body["data"].select { it["kind"] == "officer" }.pluck("role")).to eq([ "SOCIO GERENTE", "SOCIO GERENTE" ])
      expect(owners.pluck("source")).to all(eq("document:registro_acciones"))
    end

    it "keeps only the latest listing of a source" do
      travel 1.minute
      register = label_extraction("30799900013-registro")
      register["lists"]["holders"] = [ register["lists"]["holders"].first.merge("percentage" => grounded(100.0)) ]
      submission = create(:submission, tenant:)
      DocumentFacts.record!(create(:document, :extracted, submission:, document_type: "registro_acciones", extraction: register), submission)

      body = get_json("/v1/entities/#{company}/relationships?kind=owner")
      expect(body["data"].map { [ it.dig("holder", "id"), it["percentage"] ] }).to eq([ [ "ar.dni:90000001", 100.0 ] ])
    end

    it "lets a newer register replace the older one even when its holders could not be resolved" do
      travel 1.minute
      register = label_extraction("30799900013-registro")
      register["lists"]["holders"] = [ register["lists"]["holders"].first.merge("id" => rejected_field, "percentage" => grounded(100.0)) ]
      submission = create(:submission, tenant:)
      DocumentFacts.record!(create(:document, :extracted, submission:, document_type: "registro_acciones", extraction: register), submission)

      expect(get_json("/v1/entities/#{company}/relationships?kind=owner")["data"]).to eq([])
    end

    it "keeps a holder's separate holdings of equal size" do
      travel 1.minute
      register = label_extraction("30799900013-registro")
      first = register["lists"]["holders"].first
      register["lists"]["holders"] = %w[CLASE\ A CLASE\ B].map { first.merge("percentage" => grounded(50.0), "share_class" => grounded(it)) }
      submission = create(:submission, tenant:)
      DocumentFacts.record!(create(:document, :extracted, submission:, document_type: "registro_acciones", extraction: register), submission)

      expect(get_json("/v1/entities/#{company}/relationships?kind=owner")["data"].pluck("percentage")).to eq([ 50.0, 50.0 ])
    end

    it "follows corporate owners down to the requested depth", :aggregate_failures do
      tenant_document("30799900021-registro", tax_id: "30799900021")
      tenant_document("30799900072-registro", tax_id: "30799900072")
      corporate = "ar.cuit:30799900021"
      body = get_json("/v1/entities/#{corporate}/relationships?kind=owner&depth=3")

      assert_response_schema_confirm(200)
      indirect = body["data"].select { it["depth"] > 1 }
      expect(indirect).to all(include("path" => [ corporate, a_string_starting_with("ar.cuit:") ]))
      expect(indirect.sum { it["indirect_percentage"] }).to be_within(0.01).of(body["data"].find { it.dig("holder", "type") == "entity" }["percentage"])
    end

    it "rejects an unknown kind or a depth out of range", :aggregate_failures do
      [ "kind=friend", "depth=0", "depth=9", "depth=two" ].each do |query|
        get "/v1/entities/#{company}/relationships?#{query}", headers: headers

        expect(response).to have_http_status(:unprocessable_content)
        assert_response_schema_confirm(422)
      end
    end

    it "shows another tenant none of them" do
      public_fact("entity.status", "active")
      body = get_json("/v1/entities/#{company}/relationships", as: api_headers(other_tenant))
      expect(body["data"]).to eq([])
    end
  end

  describe "GET /v1/entities/{identifier}/facts" do
    it "lists every visible fact with its provenance", :aggregate_failures do
      public_fact("entity.status", "active")
      document = tenant_document("30799900013-constancia")
      hidden = tenant_document("30799900013-estatuto", of: other_tenant)
      body = get_json("/v1/entities/#{company}/facts")

      assert_response_schema_confirm(200)
      expect(body["data"].pluck("scope").tally).to include("public" => 1)
      from_document = body["data"].select { it["document"] }
      expect(from_document.map { it.dig("document", "id") }.uniq).to eq([ document.public_id ])
      expect(from_document.find { it["field"] == "entity.legal_name" }.dig("document", "span")).to include("legal_name" => include("page" => 1))
      hidden_ids = Fact.where(document_id: hidden.id).pluck(:id)
      expect(hidden_ids).not_to be_empty
      expect(body["data"].pluck("id")).not_to include(*hidden_ids)
    end

    it "includes the role lookups that put people in the company" do
      fact = Fact.create!(subject: "ar.dni:90000001", field: "person.role", scope: "public", source: "ar_igj", confidence: 1,
                          value: { "company_cuit" => "30799900021", "company_name" => "RIO CLARO ALIMENTOS S.A.", "roles" => [ "PRESIDENTE" ] },
                          observed_at: 1.day.ago, recorded_at: Time.current)
      EntityResolver.resolve!([ fact ])

      expect(get_json("/v1/entities/ar.cuit:30799900021/facts")["data"].pluck("id")).to eq([ fact.id ])
    end
  end

  describe "GET /v1/entities/{identifier}/changes" do
    it "lists the fields that changed since a submission was decided", :aggregate_failures do
      public_fact("entity.status", "active", observed_at: 2.days.ago)
      submission = create(:submission, tenant:)
      create(:decision, submission:)
      travel 1.hour
      public_fact("entity.status", "inactive", observed_at: Time.current)
      body = get_json("/v1/entities/#{company}/changes?since=#{submission.public_id}")

      assert_response_schema_confirm(200)
      expect(body["data"]).to eq([ { "field" => "entity.status", "before" => "active", "after" => "inactive" } ])
    end

    it "accepts a date-time and rejects anything else", :aggregate_failures do
      public_fact("entity.status", "active")
      %w[2020-01-01T00:00:00Z 2020-01-01t00:00:00z 2020-01-01T03:00:00%2B03:00].each do |since|
        expect(get_json("/v1/entities/#{company}/changes?since=#{since}")["data"])
          .to eq([ { "field" => "entity.status", "before" => nil, "after" => "active" } ])
      end

      [ "yesterday", "sub_#{'0' * 32}", "", "2020-02-31T00:00:00Z", "300000-01-01T00:00:00Z", "2020-01-01T00:00:00",
        "2020-01-01T24:00:00Z", "2020-01-01T12:34:00+01:75" ].each do |since|
        get "/v1/entities/#{company}/changes?since=#{since}", headers: headers
        expect(response).to have_http_status(:unprocessable_content)
      end
    end
  end
end
