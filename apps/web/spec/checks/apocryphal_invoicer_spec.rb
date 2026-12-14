require "rails_helper"

RSpec.describe ApocryphalInvoicer do
  it "fails a listed CUIT and passes a clear one" do
    expect(described_class.evaluate("tax.apocryphal" => input("ok", "tax.apocryphal" => true))).to eq(evaluation("fail", "apocryphal_listed"))
    expect(described_class.evaluate("tax.apocryphal" => input("ok", "tax.apocryphal" => false))).to eq(evaluation("pass"))
    expect(described_class.evaluate("tax.apocryphal" => input("rate_limited"))).to eq(evaluation("unverified", "source_unavailable"))
  end
end
