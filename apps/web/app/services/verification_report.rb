# The printable verification report of a case (argentina.md §2.9): the company's verified data, its
# officers, owners and attorneys, the beneficial owners, every check with its evidence and the
# decision history, each statement with its source and time. A field whose sources disagree is not
# verified, so only its name is listed.
class VerificationReport
  Citation = Data.define(:source, :observed_at, :reference)
  Line = Data.define(:label, :value, :citations)
  Person = Data.define(:name, :identifier, :detail, :citations)
  CheckLine = Data.define(:code, :label, :outcome, :outcome_label, :reason_code, :citations)

  attr_reader :case_file, :texts, :generated_at

  def self.render(submission, tenant_id:)
    report = new(CaseFile.new(submission, tenant_id:))
    ApplicationController.render(template: "reports/show", layout: "report", assigns: { report: })
  end

  def initialize(case_file, generated_at: Time.current)
    @case_file = case_file
    @texts = case_file.submission.pinned_pack.report_texts
    @generated_at = generated_at
  end

  def submission = case_file.submission
  def decision = case_file.decision
  def status_label = texts.dig("statuses", submission.status) || submission.status

  def entity_lines
    labelled_fields.filter_map do |field, label|
      profile_field = case_file.fields[field]
      next if profile_field.nil? || profile_field.conflict

      Line.new(label:, value: format_value(profile_field.value), citations: profile_field.values.flat_map(&:facts).map { cite(it) }.uniq)
    end
  end

  def conflicting_fields
    labelled_fields.filter_map { |field, label| label if case_file.fields[field]&.conflict }
  end

  # Current officers, owners and attorneys per kind, owners of corporate owners included.
  def people
    case_file.relationships.group_by { it.relationship.kind }.sort_by { |kind, _| Relationship::KINDS.index(kind) }.to_h do |kind, edges|
      [ texts.dig("relationships", kind) || kind, edges.map { person(it) } ]
    end
  end

  # The beneficial owners the ownership check derived, only when that check passed.
  def beneficial_owners
    ownership = case_file.check_runs.find { it.check_code == "ownership" }
    return unless ownership&.outcome == "pass"

    case_file.signals(ownership).fetch("beneficial_owners", []).map do |owner|
      Person.new(name: owner["name"], identifier: owner["dni"] && "DNI #{owner['dni']}",
                 detail: owner["percentage"] && "#{format_number(owner['percentage'])}%",
                 citations: case_file.evidence(ownership).grep(Document).map { cite_document(it) })
    end
  end

  def checks
    case_file.check_runs.map do |check_run|
      CheckLine.new(code: check_run.check_code, label: texts.dig("checks", check_run.check_code) || check_run.check_code,
                    outcome: check_run.outcome, outcome_label: texts.dig("outcomes", check_run.outcome) || "En curso",
                    reason_code: check_run.reason_code,
                    citations: case_file.evidence(check_run).map { it.is_a?(Document) ? cite_document(it) : cite(it) }.uniq)
    end
  end

  def history = case_file.history

  private

  def labelled_fields = texts.fetch("fields")

  def person(edge)
    relationship = edge.relationship
    detail = [ relationship.role, relationship.percentage && "#{format_number(relationship.percentage)}%",
               (edge.depth > 1 && "indirecto a través de #{edge.path.last}"), Array(relationship.powers).join(", ").presence,
               relationship.valid_to && "hasta #{relationship.valid_to.strftime('%d/%m/%Y')}" ].compact_blank.join(" · ")
    Person.new(name: relationship.name, identifier: edge.holder.primary_identifier, detail:, citations: [ cite(relationship.fact) ])
  end

  def cite(fact)
    if fact.document_id
      document = Document.without_content.find_by(id: fact.document_id)
      page = fact.cited_span["page"]
      reference = [ document&.public_id, (page && "p. #{page}") ].compact.join(", ")
      Citation.new(source: document_label(document&.document_type), observed_at: fact.observed_at, reference:)
    else
      Citation.new(source: source_name(fact.source), observed_at: fact.observed_at,
                   reference: fact.snapshot_sha256 && "SHA-256 #{fact.snapshot_sha256.first(16)}")
    end
  end

  def cite_document(document)
    Citation.new(source: document_label(document.document_type), observed_at: document.settled_at || document.created_at,
                 reference: "#{document.public_id}, SHA-256 #{document.sha256.first(16)}")
  end

  # A screening across several lists names its connectors joined by commas.
  def source_name(source) = source.split(",").map { texts.dig("sources", it) || it }.join(", ")

  def document_label(type) = "Documento: #{texts.dig('documents', type) || type}"

  def format_value(value)
    case value
    when true then "Sí"
    when false then "No"
    when Integer, Float, BigDecimal then format_number(value)
    when /\A\d{4}-\d{2}-\d{2}\z/ then Date.iso8601(value).strftime("%d/%m/%Y")
    else value.to_s
    end
  end

  def format_number(value)
    integer, fraction = format("%.2f", value.to_f).split(".")
    grouped = integer.reverse.scan(/\d{1,3}/).join(".").reverse
    fraction == "00" ? grouped : "#{grouped},#{fraction.sub(/0\z/, '')}"
  end
end
