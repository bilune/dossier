require "rails_helper"

RSpec.describe CasePeople do
  let(:pack) { Dossier::CountryPack.for("ar") }
  let(:submission) { create(:submission, reference_date: Date.new(2026, 12, 1), policy_id: "pol_ar_default") }

  def context
    documents = %w[registro_acciones acta_designacion_autoridades].index_with { Document.current(submission, it) }
    Derivations::Context.new(submission:, documents:, inputs: {}, params: {}, policy: nil)
  end

  it "screens every natural-person holder, whether identified by DNI, CUIL or a personal CUIT, or by name alone" do
    holders = [ { name: "ANA PAZ", id_type: "cuil", id: "20900000031", percentage: 5.0 },
                { name: "LUIS SOSA", id_type: "dni", id: "90000004", percentage: 95.0 },
                { name: "OTRA S.A.", id_type: "cuit", id: "30799900021", percentage: 0.0 },
                { name: "EVA RUIZ", id_type: "dni", id: rejected_field, percentage: 0.0 },
                { name: "SIN CUIT S.A.", id_type: "cuit", id: rejected_field, percentage: 0.0 } ]
    extracted_document(submission, "registro_acciones", lists: { holders: })

    expect(described_class.for(context, pack).map(&:to_h)).to contain_exactly(
      { name: "ANA PAZ", dni: "90000003" }, { name: "LUIS SOSA", dni: "90000004" }, { name: "EVA RUIZ", dni: nil }
    )
  end
end
