require "rails_helper"

RSpec.describe DocumentCheck do
  def document(status, findings = []) = build(:document, :extracted, findings:).tap { it.status = status }

  it "fails on a missing or unreadable document" do
    expect(described_class.evaluate([])).to eq(evaluation("fail", "document_missing"))
    expect(described_class.evaluate([ document("rejected") ])).to eq(evaluation("fail", "document_unreadable"))
  end

  it "fails on a blocking finding, warns on another and is unverified without an extraction" do
    expect(described_class.evaluate([ document("extracted", %w[shareholding_gap mandate_expired]) ])).to eq(evaluation("fail", "mandate_expired"))
    expect(described_class.evaluate([ document("extracted", %w[shareholding_gap]) ])).to eq(evaluation("warn", "shareholding_gap"))
    expect(described_class.evaluate([ document("failed") ])).to eq(evaluation("unverified", "extraction_unavailable"))
  end

  it "fails a file of another type than declared and warns on an unclassified one" do
    expect(described_class.evaluate([ build(:document, :extracted, warnings: %w[type_mismatch]) ])).to eq(evaluation("fail", "document_type_mismatch"))
    expect(described_class.evaluate([ build(:document, :extracted, warnings: %w[unclassified]) ])).to eq(evaluation("warn", "document_unclassified"))
    expect(described_class.evaluate([ build(:document, :extracted, warnings: %w[unclassified], findings: %w[poder_expired]) ]))
      .to eq(evaluation("fail", "poder_expired"))
  end

  it "gives the worst outcome of several uploads" do
    expect(described_class.evaluate([ document("extracted"), document("failed"), document("extracted", %w[barcode_unreadable]) ]))
      .to eq(evaluation("unverified", "extraction_unavailable"))
  end
end
