require "rails_helper"

RSpec.describe Dossier::RulePack do
  let(:pack) { Dossier::CountryPack.for("ar").rule_pack }
  let(:now) { Time.utc(2026, 12, 14, 12) }

  def fact(field, value, source: "ar_arca_ci", confidence: "1.0", observed_at: now - 3600, country_ext: {})
    { "field" => field, "value" => value, "source" => source, "confidence" => confidence,
      "observed_at" => observed_at.iso8601(6), "country_ext" => country_ext }
  end

  def connector(inputs) = { "kind" => "connector", "inputs" => inputs.transform_values { |outcome, facts = []| { "outcome" => outcome, "facts" => facts } } }

  def documents(*docs) = { "kind" => "documents", "documents" => docs }

  def document(status = "extracted", warnings: [], findings: []) = { "status" => status, "warnings" => warnings, "findings" => findings }

  def evaluate(code, inputs) = pack.evaluate(code, inputs).to_h.values

  describe "#evaluate" do
    it "maps the tax status to business existence" do
      expect(evaluate("business_existence", connector("entity.tax_status" => [ "ok", [ fact("entity.status", "active") ] ]))).to eq([ "pass", nil ])
      expect(evaluate("business_existence", connector("entity.tax_status" => [ "ok", [ fact("entity.status", "inactive") ] ])))
        .to eq(%w[fail entity_inactive])
      expect(evaluate("business_existence", connector("entity.tax_status" => [ "not_found" ]))).to eq(%w[fail entity_not_found])
    end

    it "leaves conflicting statuses unknown and an unanswered source unverified" do
      conflicting = [ fact("entity.status", nil), fact("entity.status", "inactive") ]
      expect(evaluate("business_existence", connector("entity.tax_status" => [ "ok", conflicting ]))).to eq(%w[unverified status_unknown])
      expect(evaluate("business_existence", connector("entity.tax_status" => [ "rate_limited" ]))).to eq(%w[unverified source_unavailable])
      expect(evaluate("business_existence", connector("entity.tax_status" => [ "invalid_result" ]))).to eq(%w[unverified source_error])
    end

    it "fails a listed apocryphal invoicer and warns on a missing registry record" do
      expect(evaluate("apocryphal_invoicer", connector("tax.apocryphal" => [ "ok", [ fact("tax.apocryphal", true) ] ])))
        .to eq(%w[fail apocryphal_listed])
      expect(evaluate("apocryphal_invoicer", connector("tax.apocryphal" => [ "not_found" ]))).to eq([ "pass", nil ])
      expect(evaluate("registry_existence", connector("entity.registration" => [ "not_found" ]))).to eq(%w[warn registry_record_missing])
    end

    it "warns on a bad credit situation or unpaid rejected checks" do
      bad = [ fact("credit.status", "x", country_ext: { "ar.situacion" => 3 }) ]
      unpaid = [ fact("credit.rejected_checks_unpaid", 2) ]
      expect(evaluate("credit_signal", connector("credit.debts" => [ "ok", bad ], "credit.rejected_checks" => [ "not_found" ])))
        .to eq(%w[warn credit_situation])
      expect(evaluate("credit_signal", connector("credit.debts" => [ "not_found" ], "credit.rejected_checks" => [ "ok", unpaid ])))
        .to eq(%w[warn rejected_checks_unpaid])
    end

    it "refuses untyped credit values even when an earlier rule would warn", :aggregate_failures do
      bad = [ fact("credit.status", "x", country_ext: { "ar.situacion" => 3 }) ]
      untyped = [ "ok", [ fact("credit.rejected_checks_unpaid", nil) ] ]
      expect(evaluate("credit_signal", connector("credit.debts" => [ "not_found" ], "credit.rejected_checks" => untyped))).to eq(%w[unverified source_error])
      expect(evaluate("credit_signal", connector("credit.debts" => [ "ok", bad ], "credit.rejected_checks" => untyped))).to eq(%w[unverified source_error])
      expect(evaluate("credit_signal", connector("credit.debts" => [ "ok", [ fact("credit.status", "x", country_ext: { "ar.situacion" => nil }) ] ],
                                                 "credit.rejected_checks" => [ "not_found" ])))
        .to eq(%w[unverified source_error])
    end

    it "evaluates documents, worst upload first" do
      expect(evaluate("document_poder", documents)).to eq(%w[fail document_missing])
      expect(evaluate("document_poder", documents(document("rejected")))).to eq(%w[fail document_unreadable])
      expect(evaluate("document_dni", documents(document, document("failed"), document(findings: %w[barcode_unreadable]))))
        .to eq(%w[unverified extraction_unavailable])
    end

    it "lets blocking findings win over an unclassified warning, and a type mismatch over findings" do
      expect(evaluate("document_poder", documents(document(warnings: %w[unclassified], findings: %w[poder_expired])))).to eq(%w[fail poder_expired])
      expect(evaluate("document_acta_designacion_autoridades", documents(document(warnings: %w[type_mismatch], findings: %w[mandate_expired]))))
        .to eq(%w[fail document_type_mismatch])
      expect(evaluate("document_registro_acciones", documents(document(findings: %w[shareholding_gap])))).to eq(%w[warn shareholding_gap])
    end
  end

  describe "#decide" do
    let(:approvable) do
      checks = %w[apocryphal_invoicer applicant_authorization control_proof ownership watchlists credit_signal]
               .to_h { [ it, { "outcome" => "pass", "reason_code" => nil, "inputs" => nil } ] }
      checks.merge(
        "business_existence" => { "outcome" => "pass", "inputs" => connector("entity.tax_status" => [ "ok", [ fact("entity.status", "active") ] ]) },
        "registry_existence" => { "outcome" => "pass", "inputs" => connector("entity.registration" => [ "ok", [ fact("entity.type", "SOCIEDAD ANONIMA", source: "ar_rns") ] ]) },
        "document_estatuto" => { "outcome" => "pass", "inputs" => documents(document) }
      )
    end

    def decide(checks, auto_approve: true) = pack.decide(checks:, auto_approve:, evaluated_at: now)

    it "approves only when the policy allows it and every condition holds" do
      expect(decide(approvable).outcome).to eq("approved")
      expect(decide(approvable, auto_approve: false)).to have_attributes(outcome: "needs_review", blockers: [ "auto_approve_disabled" ])
    end

    it "names each missing condition", :aggregate_failures do
      edge = ->(at) { approvable.deep_merge("business_existence" => { "inputs" => connector("entity.tax_status" => [ "ok", [ fact("entity.status", "active", observed_at: at) ] ]) }) }
      expect([ now + 0.999999, now + 1 ].map { decide(edge.call(it)).blockers }).to eq([ [], [ "authoritative_evidence_missing" ] ])

      future = approvable.deep_merge("business_existence" => { "inputs" => connector("entity.tax_status" => [ "ok", [ fact("entity.status", "active", observed_at: now + 3600) ] ]) })
      typeless = approvable.deep_merge("registry_existence" => { "inputs" => connector("entity.registration" => [ "ok", [ fact("entity.type", "SOCIEDAD ANONIMA"), fact("entity.type", nil) ] ]) })
      expect([ future, typeless ].map { decide(it).blockers }).to eq([ [ "authoritative_evidence_missing" ], [ "entity_type_not_supported" ] ])

      stale = approvable.deep_merge("business_existence" => { "inputs" => connector("entity.tax_status" => [ "ok", [ fact("entity.status", "active", observed_at: now - (25 * 3600)) ] ]) })
      mirror = approvable.deep_merge("business_existence" => { "inputs" => connector("entity.tax_status" => [ "ok", [ fact("entity.status", "active", source: "ar_rns") ] ]) })
      cooperative = approvable.deep_merge("registry_existence" => { "inputs" => connector("entity.registration" => [ "ok", [ fact("entity.type", "COOPERATIVA") ] ]) })

      expect(decide(approvable.except("watchlists")).blockers).to eq([ "watchlists_not_passed" ])
      expect(decide(approvable.deep_merge("document_estatuto" => { "outcome" => "warn" })).blockers).to eq([ "documents_not_passed" ])
      expect([ stale, mirror, cooperative ].map { decide(it).blockers })
        .to eq([ [ "authoritative_evidence_missing" ], [ "authoritative_evidence_missing" ], [ "entity_type_not_supported" ] ])
    end

    it "rejects on a hard fact only, and lists an RFI item per gap with a message" do
      expect(decide(approvable.merge("business_existence" => { "outcome" => "fail", "reason_code" => "entity_inactive" })).outcome).to eq("rejected")

      gaps = approvable.merge("document_poder" => { "outcome" => "fail", "reason_code" => "poder_expired" },
                              "document_dni" => { "outcome" => "fail", "reason_code" => "document_missing" })
      expect(decide(gaps).rfi_items).to eq([
        { "code" => "rfi.document_missing", "check" => "document_dni", "document_type" => "dni", "message" => "Falta el DNI." },
        { "code" => "rfi.poder_expired", "check" => "document_poder", "document_type" => "poder",
          "message" => "El poder está vencido: subí un poder vigente." }
      ])
    end
  end

  describe "#decide with RFIs" do
    let(:gaps) do
      { "business_existence" => { "outcome" => "pass" }, "document_poder" => { "outcome" => "fail", "reason_code" => "poder_expired" } }
    end

    def decide(checks, rfi_allowed:) = pack.decide(checks:, auto_approve: false, evaluated_at: now, rfi_allowed:)

    it "asks the applicant while RFIs are allowed, and leaves the case to review otherwise" do
      expect([ true, false ].map { decide(gaps, rfi_allowed: it).outcome }).to eq(%w[pending_rfi needs_review])
    end

    it "requests the share register for an ownership gap" do
      item = pack.rfi_item("ownership", "bo_declaration_mismatch")
      expect(item).to include("code" => "rfi.bo_declaration_mismatch", "check" => "ownership", "document_type" => "registro_acciones")
    end

    it "matches derived signals by value or by presence" do
      signals = { "register" => "extracted", "foreign_owners" => [], "incomplete_holders" => [], "natural_person_identified" => true,
                  "declaration" => "present", "declaration_matches" => true }
      derived = ->(changes) { { "kind" => "derived", "inputs" => {}, "signals" => signals.merge(changes) } }
      expect(evaluate("ownership", derived.call({}))).to eq([ "pass", nil ])
      expect(evaluate("ownership", derived.call("foreign_owners" => [ "55000000018" ]))).to eq(%w[warn foreign_owner])
    end

    it "still rejects on a hard fact" do
      rejected = gaps.merge("business_existence" => { "outcome" => "fail", "reason_code" => "entity_inactive" })
      expect(decide(rejected, rfi_allowed: true).outcome).to eq("rejected")
    end
  end

  it "refuses a rule list without a final unconditional rule" do
    rules = YAML.safe_load_file(Dossier::CountryPack::DIRECTORY + "/ar/rules.yaml")
    rules["checks"]["business_existence"]["rules"].pop

    expect { described_class.new(rules, {}) }.to raise_error(Dossier::RulePack::InvalidPack)
  end
end
