require "rails_helper"

# The same examples are checked against the generated Python models (ADR 0012).
RSpec.describe Dossier::Contracts do
  Rails.application.config.x.repository_root.glob("contracts/examples/*/*/*.json").sort.each do |path|
    it "classifies #{path.each_filename.to_a.last(3).join('/')}", example_path: path do |example|
      schema, kind = example.metadata[:example_path].each_filename.to_a.last(3)

      expect(described_class.schema(schema).valid?(JSON.parse(example.metadata[:example_path].read))).to be(kind == "valid")
    end
  end
end
