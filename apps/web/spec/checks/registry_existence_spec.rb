require "rails_helper"

RSpec.describe RegistryExistence do
  it "warns when the national registry has no record" do
    expect(described_class.evaluate("entity.registration" => input("not_found"))).to eq(evaluation("warn", "registry_record_missing"))
    expect(described_class.evaluate("entity.registration" => input("ok", "entity.type" => "SA"))).to eq(evaluation("pass"))
  end
end
