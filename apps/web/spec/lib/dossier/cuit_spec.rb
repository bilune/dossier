require "rails_helper"

RSpec.describe Dossier::Cuit do
  it "accepts valid CUITs with or without hyphens" do
    expect(described_class.error("30799900013")).to be_nil
    expect(described_class.error("30-79990001-3")).to be_nil
    expect(described_class.error("20-28123456-1")).to be_nil
  end

  it "classifies malformed values and bad check digits" do
    expect(described_class.error("3079990001")).to eq(:invalid_format)
    expect(described_class.error("3079990001X")).to eq(:invalid_format)
    expect(described_class.error("30799900014")).to eq(:invalid_check_digit)
  end

  # 1000000009: 1*5 + 9*2 = 23, 23 % 11 = 1, 11 - 1 = 10, which no digit can carry.
  it "rejects every suffix of a body whose check digit would be 10" do
    expect(described_class.check_digit("1000000009")).to be_nil
    (0..9).each { |digit| expect(described_class.error("1000000009#{digit}")).to eq(:invalid_check_digit) }
  end
end
