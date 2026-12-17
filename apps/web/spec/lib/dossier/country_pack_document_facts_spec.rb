require "rails_helper"

# Every field the document pipeline extracts must become a fact, so the pack's mapping has to name
# each field of every labelled synthetic document.
RSpec.describe Dossier::CountryPack do
  let(:mapping) { described_class.for("ar").document_facts }
  # Label keys that describe the file rather than a field read from it.
  let(:label_metadata) { %w[document_type legible] }

  def mapped_fields(rule)
    lists = rule.fetch("lists", {})
    [ rule.dig("subject", "field"), *rule.fetch("fields", {}).keys, *lists.keys,
      *lists.values.flat_map { it.fetch("merge_fields", []) + it.fetch("merge_lists", {}).keys } ].compact
  end

  it "maps every extracted field of every document type" do
    labels = Rails.configuration.x.repository_root.glob("fixtures/synthetic/labels/*.json").map { JSON.parse(it.read) }
    unmapped = labels.flat_map do |label|
      (label.keys - label_metadata - mapped_fields(mapping.fetch(label["document_type"]))).map { "#{label['document_type']}.#{it}" }
    end

    expect(unmapped.uniq).to be_empty
  end
end
