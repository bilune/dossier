# Records the grounded values of an extracted document as tenant-scoped facts that cite it (ADR 0003),
# mapped to canonical fields by the country pack, and resolves them into nodes and relationships.
module DocumentFacts
  SOURCE = "document".freeze
  # Grounded by the verifier in a quote, but read by a model.
  CONFIDENCE = 0.9

  # A case pinned to a pack version that is no longer deployed keeps its extraction and records no
  # facts, rather than mapping them with rules it was not pinned to.
  def self.record!(document, submission)
    mapping = begin
      submission.pinned_pack.document_facts[document.document_type]
    rescue Dossier::CountryPack::VersionMismatch => error
      Rails.logger.error("pack_version_mismatch submission=#{submission.public_id} #{error.message}")
      nil
    end
    return [] unless mapping

    extraction = document.extraction
    subject = subject(mapping.fetch("subject"), extraction.fetch("fields"), submission) or return []

    facts = scalar_facts(mapping, extraction) + list_facts(mapping, extraction)
    facts = facts.map do |field, value, span|
      Fact.create!(subject:, field:, value:, scope: "tenant", tenant_id: document.tenant_id, source: SOURCE,
                   document_id: document.id, document_span: span, confidence: CONFIDENCE,
                   observed_at: document.created_at, recorded_at: Time.current)
    end
    EntityResolver.resolve!(facts)
    facts
  end

  def self.subject(rule, fields, submission)
    value = grounded(fields[rule["field"]]) if rule["field"]
    value ||= submission.tax_id if rule["fallback"] == "submission"
    Fact.subject_key(rule.fetch("scheme"), value.to_s) if value
  end

  def self.scalar_facts(mapping, extraction)
    mapping.fetch("fields", {}).filter_map do |name, field|
      extracted = extraction.fetch("fields")[name]
      [ field, extracted["value"], { name => span(extracted) } ] if grounded(extracted)
    end
  end

  # One fact per item with at least one grounded field.
  def self.list_facts(mapping, extraction)
    mapping.fetch("lists", {}).flat_map do |list, rule|
      merged, merged_spans = merged_values(rule, extraction)
      extraction.fetch("lists").fetch(list, []).filter_map do |item|
        own = item.select { |_, extracted| grounded(extracted) }
        next if own.empty?

        [ rule.fetch("field"), own.transform_values { it["value"] }.merge(merged),
          own.transform_values { span(it) }.merge(merged_spans) ]
      end
    end
  end

  def self.merged_values(rule, extraction)
    fields = rule.fetch("merge_fields", []).filter_map do |name|
      extracted = extraction.fetch("fields")[name]
      [ name, extracted ] if grounded(extracted)
    end.to_h
    values = fields.transform_values { it["value"] }
    spans = fields.transform_values { span(it) }
    rule.fetch("merge_lists", {}).each do |list, field|
      items = extraction.fetch("lists").fetch(list, []).filter_map { it[field] if grounded(it[field]) }
      values[list] = items.map { it["value"] }
      spans[list] = items.map { span(it) }
    end
    [ values, spans ]
  end

  def self.grounded(extracted)
    extracted["value"] if extracted && extracted["status"] == "grounded" && !extracted["value"].nil?
  end

  def self.span(extracted) = extracted.slice("page", "start", "end")
  private_class_method :subject, :scalar_facts, :list_facts, :merged_values, :grounded, :span
end
