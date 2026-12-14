require "rails_helper"

RSpec.describe Derivations::ControlProof do
  def submission_with(applicant_dni: "90000007", identity: nil, account: nil)
    submission = create(:submission, tax_id: "30799900013", reference_date: Date.new(2026, 12, 1),
                                     applicant: { "dni" => applicant_dni, "name" => "X" },
                                     identity_verification: identity, bank_account: account)
    %w[30799900013-constancia 30799900013-estatuto 30799900013-acta].each do |name|
      extraction = label_extraction(name)
      create(:document, :extracted, submission:, document_type: extraction.fetch("document_type"), extraction:)
    end
    submission
  end

  def outcome(submission, inputs: {}) = derived_outcome("control_proof", submission, inputs:)

  let(:identity) { { "result" => "match", "dni" => "90000007" } }
  let(:account) { { "titular_cuit" => "30799900013", "result" => "match" } }

  it "passes with an identity verification and a bank account the company holds" do
    expect(outcome(submission_with(identity:, account:))).to eq([ "pass" ])
  end

  it "warns with one signal" do
    expect(outcome(submission_with(identity:))).to eq(%w[warn control_proof_single_signal])
  end

  it "counts the officer match as a signal" do
    submission = submission_with(applicant_dni: "90000001", account:)
    expect(outcome(submission, inputs: igj_roles("30799900013", "SOCIO GERENTE"))).to eq([ "pass" ])
  end

  it "ignores a verification of someone else and an account held by another CUIT" do
    submission = submission_with(identity: identity.merge("dni" => "90000001"), account: account.merge("titular_cuit" => "30799900021"))
    expect(outcome(submission)).to eq(%w[unverified control_proof_unavailable])
  end

  it "ignores results that did not match" do
    submission = submission_with(identity: identity.merge("result" => "no_match"), account: account.merge("result" => "no_match"))
    expect(outcome(submission)).to eq(%w[unverified control_proof_unavailable])
  end
end
