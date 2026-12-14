require "rails_helper"

RSpec.describe CreditSignal do
  let(:clean) { input("not_found") }

  it "warns at situation 3 or worse and on unpaid rejected checks" do
    bad_debt = ConnectorInput.new(outcome: "ok", facts: [ Fact.new(field: "credit.status", value: "x", country_ext: { "ar.situacion" => 3 }) ])

    expect(described_class.evaluate("credit.debts" => bad_debt, "credit.rejected_checks" => clean)).to eq(evaluation("warn", "credit_situation"))
    expect(described_class.evaluate("credit.debts" => clean, "credit.rejected_checks" => input("ok", "credit.rejected_checks_unpaid" => 2)))
      .to eq(evaluation("warn", "rejected_checks_unpaid"))
    expect(described_class.evaluate("credit.debts" => clean, "credit.rejected_checks" => clean)).to eq(evaluation("pass"))
  end

  it "is a source error when a value it compares is not an integer" do
    expect(described_class.evaluate("credit.debts" => clean, "credit.rejected_checks" => input("ok", "credit.rejected_checks_unpaid" => nil)))
      .to eq(evaluation("unverified", "source_error"))
  end

  it "is unverified when either input is down" do
    expect(described_class.evaluate("credit.debts" => clean, "credit.rejected_checks" => input("unavailable")))
      .to eq(evaluation("unverified", "source_unavailable"))
  end
end
