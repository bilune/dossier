require "rails_helper"

RSpec.describe Derivations::Ownership do
  let(:pack) { Legajo::CountryPack.for("ar") }
  let(:tenant) { create(:tenant) }
  let(:submission) { create(:submission, tenant:, tax_id: "30799900013", reference_date: Date.new(2026, 12, 1), declared_beneficial_owners: declared) }
  let(:declared) { nil }
  let(:officers) do
    [ { name: "JUAN CARLOS PEREYRA", dni: "90000001", role: "SOCIO GERENTE", mandate_start: "2024-05-10", mandate_end: "2027-05-10" } ]
  end

  def holder(name, id, percentage, id_type: "dni") = { name:, id_type:, id:, percentage: }

  def register(*holders, of: submission)
    extracted_document(of, "registro_acciones", lists: { holders: })
  end

  # Records another company's register for the same tenant, as its own case would (#35).
  def known_register(cuit, *holders)
    other = create(:submission, tenant:, tax_id: cuit)
    DocumentFacts.record!(register(*holders, of: other), other)
  end

  def signals
    documents = pack.checks.fetch("ownership").documents.index_with { Document.current(submission, it) }
    context = Derivations::Context.new(submission:, documents:, inputs: {}, params: pack.checks.fetch("ownership").params,
                                       policy: pack.policy)
    JSON.parse(described_class.call(context).to_json)
  end

  def evaluate
    evaluation = pack.rule_pack.evaluate("ownership", { "kind" => "derived", "inputs" => {}, "signals" => signals })
    [ evaluation.outcome, evaluation.reason_code ].compact
  end

  context "with a 50/50 SRL" do
    before { register(holder("JUAN CARLOS PEREYRA", "90000001", 50.0), holder("MARIA LAURA GOMEZ", "90000002", 50.0)) }

    context "when declared as without beneficial owners" do
      let(:declared) { [] }

      it("warns that the declaration differs") { expect(evaluate).to eq(%w[warn bo_declaration_mismatch]) }
    end

    context "when both partners are declared" do
      let(:declared) { [ { "name" => "PEREYRA", "dni" => "90000001" }, { "name" => "GOMEZ", "dni" => "90000002" } ] }

      it "passes with both as beneficial owners" do
        expect(evaluate).to eq(%w[pass])
        expect(signals["beneficial_owners"].pluck("dni", "percentage")).to eq([ [ "90000001", 50.0 ], [ "90000002", 50.0 ] ])
      end
    end

    it("warns without a declaration") { expect(evaluate).to eq(%w[warn bo_declaration_missing]) }
  end

  it "stops the chain at a foreign corporate owner with warn" do
    register(holder("HOLDING DEL PLATA LLC", "55000000018", 40.0, id_type: "cuit"), holder("JUAN CARLOS PEREYRA", "90000001", 60.0))

    expect(evaluate).to eq(%w[warn foreign_owner])
    expect(signals["foreign_owners"]).to eq(%w[55000000018])
  end

  context "with a corporate holder" do
    let(:declared) { [ { "name" => "QUIROGA", "dni" => "90000006" }, { "name" => "GOMEZ", "dni" => "90000002" }, { "name" => "PEREYRA", "dni" => "90000001" } ] }

    before do
      register(holder("ANA BELEN QUIROGA", "90000006", 40.0), holder("ANDES MINERA DEL SUR S.A.", "30799900072", 35.0, id_type: "cuit"),
               holder("JUAN CARLOS PEREYRA", "90000001", 25.0))
    end

    it "multiplies along the path and adds across paths" do
      known_register("30799900072", holder("MARIA LAURA GOMEZ", "90000002", 70.0), holder("ANA BELEN QUIROGA", "90000006", 30.0))

      expect(evaluate).to eq(%w[pass])
      expect(signals["beneficial_owners"].pluck("dni", "percentage")).to eq([ [ "90000001", 25.0 ], [ "90000002", 24.5 ], [ "90000006", 50.5 ] ])
    end

    it "cites the holder's register as supporting evidence" do
      known_register("30799900072", holder("MARIA LAURA GOMEZ", "90000002", 70.0), holder("ANA BELEN QUIROGA", "90000006", 30.0))

      expect(signals["supporting_documents"]).to contain_exactly(include("document_id" => start_with("doc_")))
    end

    it "treats a holder's latest register with an unidentified row as incomplete" do
      known_register("30799900072", holder("MARIA LAURA GOMEZ", "90000002", 100.0))
      travel 1.minute
      known_register("30799900072", holder("MARIA LAURA GOMEZ", "90000002", 70.0), holder("SIN DOCUMENTO", rejected_field, 30.0))

      expect(evaluate).to eq(%w[warn ownership_chain_incomplete])
    end

    it "treats a holder's register over its capital as incomplete" do
      known_register("30799900072", holder("MARIA LAURA GOMEZ", "90000002", 80.0), holder("ANA BELEN QUIROGA", "90000006", 80.0))

      expect(evaluate).to eq(%w[warn ownership_chain_incomplete])
    end

    it "warns when the holder's owners are unknown" do
      expect(evaluate).to eq(%w[warn ownership_chain_incomplete])
      expect(signals["incomplete_holders"]).to eq(%w[30799900072])
    end

    it "ignores another tenant's knowledge of the holder" do
      other = create(:submission, tax_id: "30799900072")
      DocumentFacts.record!(register(holder("MARIA LAURA GOMEZ", "90000002", 100.0), of: other), other)

      expect(evaluate).to eq(%w[warn ownership_chain_incomplete])
    end
  end

  it "treats a cycle as an incomplete chain" do
    register(holder("ANDES MINERA DEL SUR S.A.", "30799900072", 100.0, id_type: "cuit"))
    known_register("30799900072", holder("PAMPA SUR LOGISTICA S.R.L.", "30799900013", 100.0, id_type: "cuit"))

    expect(evaluate).to eq(%w[warn ownership_chain_incomplete])
  end

  it "warns without a register" do
    expect(evaluate).to eq(%w[warn register_missing])
  end

  context "when nobody reaches the threshold" do
    let(:declared) { [] }

    it "names the officers in force as senior managing officials" do
      register(*Array.new(12) { holder("SOCIO #{it}", (90_000_100 + it).to_s, 8.0) })
      extracted_document(submission, "acta_designacion_autoridades", lists: { officers: })

      expect(evaluate).to eq(%w[pass])
      expect(signals["senior_managing_officials"]).to eq([ { "dni" => "90000001", "name" => "JUAN CARLOS PEREYRA", "role" => "SOCIO GERENTE" } ])
    end

    it "fails when no natural person is identified" do
      register(holder("SOCIO", "90000100", 5.0))

      expect(evaluate).to eq(%w[fail beneficial_owner_unidentified])
    end
  end
end
