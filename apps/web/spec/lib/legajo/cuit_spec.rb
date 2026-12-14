require "rails_helper"

RSpec.describe Legajo::Cuit do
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

  it "rejects every body whose check digit would be 10" do
    body = (1_000_000_000..).lazy.map(&:to_s).find { |b| described_class.check_digit(b).nil? }

    (0..9).each { |digit| expect(described_class.error("#{body}#{digit}")).to eq(:invalid_check_digit) }
  end
end
