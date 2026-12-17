require "open3"

# The interpreter must run without Rails (apps/web/AGENTS.md, lib/dossier).
RSpec.describe "Dossier::RulePack without Rails" do # rubocop:disable RSpec/DescribeClass
  it "evaluates a connector check in plain Ruby" do
    script = <<~RUBY
      require "dossier/country_pack"
      inputs = { "kind" => "connector", "inputs" => { "entity.tax_status" => { "outcome" => "ok",
        "facts" => [ { "field" => "entity.status", "value" => "active" } ] } } }
      print Dossier::CountryPack.for("ar").rule_pack.evaluate("business_existence", inputs).outcome
    RUBY
    output, status = Open3.capture2e(RbConfig.ruby, "-I", File.expand_path("../../../lib", __dir__), "-e", script)

    expect([ output, status.success? ]).to eq([ "pass", true ])
  end
end
