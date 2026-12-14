require "rails_helper"

RSpec.describe Legajo::Redactor do
  it "masks CUIT and CUIL with or without dashes" do
    expect(described_class.redact("cuit 30-71234567-1 and 20281234561")).to eq("cuit **** and ****")
  end

  it "masks DNI with or without dots" do
    expect(described_class.redact("dni 28.123.456 or 28123456")).to eq("dni **** or ****")
  end

  it "leaves short numbers alone" do
    expect(described_class.redact("retry 3 of 250")).to eq("retry 3 of 250")
  end
end
