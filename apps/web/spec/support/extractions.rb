# Builds DocumentExtraction payloads (contracts/schemas/document_extraction.json) for specs.
module ExtractionHelpers
  def grounded(value, page: 1) = { "status" => "grounded", "value" => value, "page" => page, "start" => 0, "end" => 10, "reason" => nil }

  def rejected_field = { "status" => "rejected", "value" => nil, "page" => 1, "start" => nil, "end" => nil, "reason" => "not_in_quote" }

  # `fields` and list items map names to plain values (grounded) or to full extracted fields.
  def extraction_for(document_type, fields: {}, lists: {}, findings: [])
    wrap = ->(values) { values.transform_keys(&:to_s).transform_values { it.is_a?(Hash) && it.key?("status") ? it : grounded(it) } }
    { "document_sha256" => "0" * 64, "document_type" => document_type, "schema_version" => "#{document_type}@1",
      "fields" => wrap.call(fields), "lists" => lists.to_h { |name, items| [ name.to_s, items.map { wrap.call(it) } ] },
      "findings" => findings.map { { "code" => it, "field" => nil, "message" => it } } }
  end

  def extracted_document(submission, document_type, **extraction)
    create(:document, :extracted, submission:, document_type:, content: "#{document_type} #{SecureRandom.hex(4)}",
                                  extraction: extraction_for(document_type, **extraction))
  end
end

RSpec.configure do |config|
  config.include ExtractionHelpers
end
