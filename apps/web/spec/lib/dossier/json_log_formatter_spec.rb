require "rails_helper"

RSpec.describe Dossier::JsonLogFormatter do
  it "writes one JSON object per line with identifiers masked" do
    line = described_class.new.call("INFO", Time.utc(2026, 1, 2), nil, "lookup 30-71234567-1")

    expect(JSON.parse(line)).to include("level" => "INFO", "message" => "lookup ****")
  end
end
