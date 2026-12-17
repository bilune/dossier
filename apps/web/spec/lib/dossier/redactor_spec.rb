require "rails_helper"

RSpec.describe Dossier::Redactor do
  it "masks CUIT and CUIL with or without dashes" do
    expect(described_class.redact("cuit 30-71234567-1 and 20281234561")).to eq("cuit **** and ****")
  end

  it "masks DNI with or without dots" do
    expect(described_class.redact("dni 28.123.456 or 28123456")).to eq("dni **** or ****")
  end

  it "masks identifiers in query paths, with the colon plain or percent-encoded" do
    expect(described_class.redact("GET /v1/persons/ar.dni:90000001 and /v1/persons/ar.dni%3A90000001 and /v1/entities/ar.cuit%3a30799900013"))
      .to eq("GET /v1/persons/ar.dni:**** and /v1/persons/ar.dni**** and /v1/entities/ar.cuit****")
  end

  it "leaves short numbers alone" do
    expect(described_class.redact("retry 3 of 250")).to eq("retry 3 of 250")
  end
end
