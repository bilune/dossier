# Derived checks turn the documents they read, and their connector inputs, into signals the rule pack
# matches on. A derivation is pure over its context; its signals are captured with the inputs.
module Derivations
  Context = Data.define(:submission, :documents, :inputs, :params, :policy) do
    # The latest extracted document of a type, if any.
    def extracted(document_type) = documents.fetch(document_type, []).select { it.status == "extracted" }.last

    def extracted_all(document_type) = documents.fetch(document_type, []).select { it.status == "extracted" }
  end

  # Grounded values only: a value the verifier rejected says nothing.
  def self.fields(document)
    document.extraction.fetch("fields").filter_map { |name, field| [ name, field["value"] ] if grounded?(field) }.to_h
  end

  def self.list(document, name)
    document.extraction.fetch("lists").fetch(name, []).map do |item|
      item.filter_map { |field, extracted| [ field, extracted["value"] ] if grounded?(extracted) }.to_h
    end
  end

  def self.grounded?(field) = field["status"] == "grounded" && !field["value"].nil?

  # Officers whose mandate covers the date; a mandate without both ends is not known to be in force.
  def self.in_force?(officer, date)
    start = parse_date(officer["mandate_start"])
    finish = parse_date(officer["mandate_end"])
    start && finish && date && start <= date && date <= finish
  end

  def self.parse_date(value)
    Date.iso8601(value) if value.is_a?(String)
  rescue Date::Error
    nil
  end

  def self.dni(value) = (value.to_i.to_s if value.to_s.match?(EntityResolver::DNI))
end
