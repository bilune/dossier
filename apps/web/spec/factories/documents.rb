FactoryBot.define do
  factory :document do
    submission
    tenant_id { submission.tenant_id }
    document_type { "estatuto" }
    content { "%PDF-1.7 synthetic #{document_type}" }
    sha256 { Digest::SHA256.hexdigest(content) }
    byte_size { content.bytesize }

    # A clean extraction for the document's own bytes, the shape the pipeline answers.
    trait :extracted do
      status { "extracted" }
      settled_at { Time.current }
      transient { findings { [] } }
      extraction do
        { "document_sha256" => sha256, "document_type" => document_type, "schema_version" => "#{document_type}@1",
          "fields" => {}, "lists" => {}, "findings" => findings.map { { "code" => it, "field" => nil, "message" => it } } }
      end
    end
  end
end
