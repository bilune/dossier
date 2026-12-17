require "rails_helper"

RSpec.describe EntityResolver do
  let(:submission) { create(:submission, tax_id: "30799900013") }
  let(:officers) do
    [ { name: "JUAN CARLOS PEREYRA", dni: "90000001", role: "SOCIO GERENTE", mandate_start: "2024-05-10", mandate_end: "2027-05-10" },
      { name: "MARIA LAURA GOMEZ", dni: "90000002", role: "SOCIO GERENTE", mandate_start: "2024-05-10", mandate_end: "2027-05-10" } ]
  end

  def record_document(document_type, **extraction)
    DocumentFacts.record!(extracted_document(submission, document_type, **extraction), submission)
  end

  def public_fact(subject, field, value, source:, observed_at: Time.current)
    Fact.create!(subject:, field:, value:, scope: "public", source:, confidence: 1, observed_at:, recorded_at: Time.current)
      .tap { EntityResolver.resolve!([ it ]) }
  end

  def company = Entity.find_by!(primary_identifier: "ar.cuit:30799900013")
  def person(dni) = Person.find_by!(primary_identifier: "ar.dni:#{dni}")

  describe DocumentFacts do
    it "records one tenant fact per grounded officer, citing the document", :aggregate_failures do
      facts = record_document("acta_designacion_autoridades", fields: { legal_name: "PAMPA SUR LOGISTICA S.R.L." },
                                                              lists: { officers: })

      officer_facts = facts.select { it.field == "entity.officer" }
      expect(officer_facts.map(&:subject)).to all(eq("ar.cuit:30799900013"))
      expect(officer_facts.map { it.value["dni"] }).to eq(%w[90000001 90000002])
      expect(officer_facts).to all(have_attributes(scope: "tenant", tenant_id: submission.tenant_id, source: "document",
                                                   document_id: be_present))
      expect(officer_facts.first.document_span).to include("dni" => { "page" => 1, "start" => 0, "end" => 10 })
    end

    it "records nothing for a rejected field" do
      facts = record_document("estatuto", fields: { legal_name: rejected_field, registry: "Inspección General de Justicia" })

      expect(facts.map(&:field)).to eq(%w[entity.registry])
    end

    it "merges the poder's powers and validity into each attorney" do
      facts = record_document("poder", fields: { grantor_cuit: "30799900013", valid_until: "2027-06-30", granted_on: "2025-03-18" },
                                       lists: { attorneys: [ { name: "PABLO MARTIN ROLDAN", dni: "90000007" } ],
                                                powers: [ { power: "administracion" }, { power: "bancario" } ] })

      attorney = facts.find { it.field == "entity.attorney" }
      expect(attorney.value).to include("dni" => "90000007", "powers" => %w[administracion bancario], "valid_until" => "2027-06-30")
      expect(attorney.document_span["powers"]).to eq([ { "page" => 1, "start" => 0, "end" => 10 } ] * 2)
      expect(Relationship.find_by!(kind: "attorney")).to have_attributes(valid_to: Date.new(2027, 6, 30), powers: %w[administracion bancario])
    end

    it "keeps the extraction and records nothing when the pinned pack is not deployed" do
      submission.update!(pack_version: "0.0.1")

      expect(described_class.record!(extracted_document(submission, "estatuto", fields: { legal_name: "X" }), submission)).to eq([])
    end
  end

  describe EntityResolver do
    it "resolves the same CUIT from ARCA, IGJ and a document to one company" do
      public_fact("ar.cuit:30799900013", "entity.status", "active", source: "ar_arca_ci")
      public_fact("ar.cuit:30799900013", "entity.officer", { "name" => "PEREYRA JUAN CARLOS", "role" => "SOCIO GERENTE",
                                                             "document_type" => "DNI", "document_number" => "90000001" }, source: "ar_igj")
      record_document("constancia_inscripcion_arca", fields: { cuit: "30799900013", legal_name: "PAMPA SUR LOGISTICA S.R.L." })

      expect(Entity.count).to eq(1)
      expect(company.identifiers.map(&:subject_key).uniq).to eq(%w[ar.cuit:30799900013])
    end

    it "keeps a person known by DNI and by CUIL as one node" do
      record_document("acta_designacion_autoridades", lists: { officers: })
      public_fact("ar.dni:90000001", "person.tax_id", "20900000015", source: "ar_arca_a13")
      public_fact("ar.cuil:20900000015", "person.last_name", "PEREYRA", source: "ar_arca_a13")

      expect(Person.where(primary_identifier: "ar.dni:90000001").count).to eq(1)
      expect(person("90000001").identifiers.map(&:subject_key).uniq).to contain_exactly("ar.dni:90000001", "ar.cuil:20900000015")
    end

    it "links an officer listed by IGJ and by an acta through two scoped relationships" do
      public_fact("ar.dni:90000001", "person.role", { "company_cuit" => "30799900013", "company_name" => "PAMPA SUR",
                                                      "roles" => [ "SOCIO GERENTE" ] }, source: "ar_igj")
      record_document("acta_designacion_autoridades", lists: { officers: })

      relationships = Relationship.where(kind: "officer", holder_id: person("90000001").id, entity: company)
      expect(relationships.map { [ it.scope, it.source ] }).to contain_exactly(%w[public ar_igj], %w[tenant document])
      expect(relationships.find_by(scope: "tenant")).to have_attributes(role: "SOCIO GERENTE", valid_to: Date.new(2027, 5, 10))
    end

    it "proposes a name-only holder instead of merging it" do
      record_document("acta_designacion_autoridades", lists: { officers: })
      record_document("registro_acciones", lists: { holders: [ { name: "Juan Carlos Pereyra", id_type: "dni", id: rejected_field,
                                                                 percentage: 60.0 } ] })

      expect(Relationship.where(kind: "owner")).to be_empty
      expect(ResolutionProposal.sole).to have_attributes(kind: "owner", person: person("90000001"), score: 1, scope: "tenant")
    end

    it "does not propose from another tenant's relationships" do
      other = create(:submission, tax_id: "30799900013")
      DocumentFacts.record!(extracted_document(other, "acta_designacion_autoridades", lists: { officers: }), other)
      record_document("registro_acciones", lists: { holders: [ { name: "JUAN CARLOS PEREYRA", id: rejected_field } ] })

      expect(ResolutionProposal.count).to eq(0)
    end

    it "creates no node for a CUIL whose embedded DNI is malformed" do
      public_fact("ar.cuil:20001234561", "person.last_name", "PEREYRA", source: "ar_arca_a13")

      expect(Person.count).to eq(0)
    end

    it "never resolves a company-prefixed CUIL" do
      record_document("registro_acciones", lists: { holders: [ { name: "PAMPA SUR", id_type: "cuil", id: "30799900013" } ] })

      expect(Relationship.where(kind: "owner")).to be_empty
    end

    it "links an IGJ officer only through a DNI" do
      public_fact("ar.cuit:30799900013", "entity.officer", { "name" => "PEREYRA JUAN CARLOS", "document_type" => "PASAPORTE",
                                                             "document_number" => "90000001" }, source: "ar_igj")

      expect(Relationship.count).to eq(0)
      expect(Person.count).to eq(0)
    end

    it "skips relationship facts of an unexpected shape" do
      public_fact("ar.cuit:30799900013", "entity.officer", nil, source: "ar_igj")
      public_fact("ar.dni:90000001", "person.role", { "company_cuit" => "30799900013", "roles" => "SOCIO GERENTE" }, source: "ar_igj")

      expect(Relationship.count).to eq(0)
    end

    it "shows an identifier read from a document only to that tenant", :aggregate_failures do
      public_fact("ar.dni:90000001", "person.last_name", "PEREYRA", source: "ar_arca_a13")
      record_document("registro_acciones", lists: { holders: [ { name: "JUAN CARLOS PEREYRA", id_type: "cuil", id: "20900000015" } ] })

      other_tenant = create(:tenant)
      own = EntityProfile.for(person("90000001"), tenant_id: submission.tenant_id)
      other = EntityProfile.for(person("90000001"), tenant_id: other_tenant.id)
      under_rls = Dossier::TenantScope.within(other_tenant.id) { person("90000001").identifiers.map(&:subject_key) }
      expect(own.identifiers.map(&:subject_key)).to eq(%w[ar.cuil:20900000015 ar.dni:90000001])
      expect([ other.identifiers.map(&:subject_key), other.subjects ]).to eq([ %w[ar.dni:90000001] ] * 2)
      expect(under_rls).to eq(%w[ar.dni:90000001])
    end

    it "relates a corporate holder as a company" do
      record_document("registro_acciones", lists: { holders: [ { name: "ANDES MINERA DEL SUR S.A.", id_type: "cuit", id: "30799900072",
                                                                 percentage: 35.0 } ] })

      owner = Relationship.find_by!(kind: "owner")
      expect(owner).to have_attributes(holder_type: "entity", percentage: 35)
      expect(owner.holder.primary_identifier).to eq("ar.cuit:30799900072")
    end
  end

  describe EntityProfile do
    it "marks differing legal names as a conflict and keeps both facts" do
      public_fact("ar.cuit:30799900013", "entity.legal_name", "PAMPA SUR LOGISTICA SRL", source: "ar_arca_ci", observed_at: 1.hour.ago)
      record_document("estatuto", fields: { legal_name: "PAMPA NORTE S.R.L." })

      field = described_class.for(company, tenant_id: submission.tenant_id).fields.find { it.field == "entity.legal_name" }
      expect(field.conflict).to be(true)
      expect(field.values.map(&:value)).to eq([ "PAMPA SUR LOGISTICA SRL", "PAMPA NORTE S.R.L." ])
      expect(field.values.flat_map(&:facts).map(&:source)).to eq(%w[ar_arca_ci document])
    end

    it "treats the same name written differently as agreement" do
      public_fact("ar.cuit:30799900013", "entity.legal_name", "PAMPA SUR LOGISTICA SRL", source: "ar_arca_ci")
      record_document("estatuto", fields: { legal_name: "Pampa Sur Logística S.R.L." })

      field = described_class.for(company, tenant_id: submission.tenant_id).fields.find { it.field == "entity.legal_name" }
      expect(field).to have_attributes(conflict: false, value: "Pampa Sur Logística S.R.L.")
    end

    it "reads a person's facts recorded under their CUIT" do
      public_fact("ar.cuit:20900000015", "credit.status", "normal", source: "ar_bcra_cdeu")

      profile = described_class.for(person("90000001"), tenant_id: submission.tenant_id)
      expect(profile.fields.map(&:field)).to eq(%w[credit.status])
    end

    it "leaves out another tenant's document facts, also under row-level security" do
      public_fact("ar.cuit:30799900013", "entity.status", "active", source: "ar_arca_ci")
      record_document("estatuto", fields: { legal_name: "PAMPA SUR LOGISTICA S.R.L." })
      other_tenant = create(:tenant)

      expect(described_class.for(company, tenant_id: other_tenant.id).fields.map(&:field)).to eq(%w[entity.status])
      fields = Dossier::TenantScope.within(other_tenant.id) { described_class.for(company, tenant_id: other_tenant.id).fields.map(&:field) }
      expect(fields).to eq(%w[entity.status])
      fields = Dossier::TenantScope.within(other_tenant.id) { Fact.where(subject: "ar.cuit:30799900013").pluck(:field) }
      expect(fields).to eq(%w[entity.status])
    end
  end
end
