FactoryBot.define do
  factory :document do
    submission
    tenant_id { submission.tenant_id }
    document_type { "estatuto" }
    content { "%PDF-1.7 synthetic #{document_type}" }
    sha256 { Digest::SHA256.hexdigest(content) }
    byte_size { content.bytesize }

    # The pipeline's answers for the document's own bytes: an accepted validation and an extraction.
    trait :extracted do
      status { "extracted" }
      settled_at { Time.current }
      transient do
        findings { [] }
        warnings { [] }
      end
      validation do
        { "sha256" => sha256, "status" => "accepted", "page_count" => 1, "document_type" => document_type,
          "confidence" => 0.9, "declared_type" => document_type, "errors" => [],
          "warnings" => warnings.map { { "code" => it, "message" => it, "page" => nil } } }
      end
      extraction do
        { "document_sha256" => sha256, "document_type" => document_type, "schema_version" => "#{document_type}@1",
          "fields" => {}, "lists" => {}, "findings" => findings.map { { "code" => it, "field" => nil, "message" => it } } }
      end
    end
  end
end
