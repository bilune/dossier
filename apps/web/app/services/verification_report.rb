# The printable verification report of a case (argentina.md §2.9): the company's verified data, its
# officers, owners and attorneys, the beneficial owners, every check with its evidence and the
# decision history, each statement with its source and time. Only verified data appears: a field
# whose sources disagree is named and left out, a document counts only when it is one of this case's
# and, for an acta or a poder, the applicant-authorization check tied it to the company, and owners
# of corporate owners appear only when the ownership check passed.
class VerificationReport
  Citation = Data.define(:source, :observed_at, :reference)
  Line = Data.define(:label, :value, :citations)
  Person = Data.define(:name, :identifier, :detail, :citations)
  CheckLine = Data.define(:code, :label, :outcome, :outcome_label, :reason_code, :citations)

  # A newer "no debts reported" answer supersedes these figures, which stay in the profile.
  DEBT_FIELDS = %w[credit.status credit.total_debt_ars credit.max_days_late].freeze
  # The applicant-authorization signal that ties each kind of document to the company.
  TYING_SIGNALS = { "acta_designacion_autoridades" => %w[acta matches], "poder" => %w[attorney valid] }.freeze

  attr_reader :case_file, :texts, :generated_at

  # A case being processed again has check runs in flight, which would no longer show what the
  # recorded decision rested on.
  def self.available?(submission)
    submission.status != "processing" && submission.decisions.exists? &&
      submission.check_runs.where.not(state: "completed").none?
  end

  def self.render(submission, tenant_id:)
    report = new(CaseFile.new(submission, tenant_id:))
    ApplicationController.render(template: "reports/show", layout: "report", assigns: { report: })
  end

  # Texts come from the deployed pack, so a case decided under an older pack still has its report;
  # the versions it was decided with are printed from its own records.
  def initialize(case_file, generated_at: Time.current)
    @case_file = case_file
    @texts = Dossier::CountryPack.for(case_file.submission.country_code).report_texts
    @generated_at = generated_at
  end

  def submission = case_file.submission
  def decision = case_file.decision

  def text(key, **values)
    template = texts.dig(*key.split(".")) or raise KeyError, "report text #{key} missing"
    template.gsub(/%\{(\w+)\}/) { values.fetch(::Regexp.last_match(1).to_sym) }
  end

  def label(group, code) = texts.dig(group, code) || code

  def entity_lines
    texts.fetch("fields").filter_map do |field, label|
      facts = verified_facts(field)
      next if facts.empty? || conflict?(field, facts) || superseded?(field)

      Line.new(label:, value: format_value(field, facts.last.value), citations: facts.map { cite(it) }.uniq)
    end
  end

  def conflicting_fields
    texts.fetch("fields").filter_map { |field, label| label if conflict?(field, verified_facts(field)) }
  end

  # Current officers, owners and attorneys per kind, owners of corporate owners included.
  def people
    edges = case_file.relationships.select { it.depth > 1 ? ownership_passed? : verified?(it.relationship.fact) }
    edges.group_by { it.relationship.kind }.sort_by { |kind, _| Relationship::KINDS.index(kind) }.to_h do |kind, kind_edges|
      [ label("relationships", kind), kind_edges.map { person(it) } ]
    end
  end

  # The beneficial owners the ownership check derived, only when that check passed.
  def beneficial_owners
    return unless ownership_passed?

    ownership = check_run("ownership")
    citations = case_file.evidence(ownership).grep(Document).map { cite_document(it) }
    case_file.signals(ownership).fetch("beneficial_owners", []).map do |owner|
      Person.new(name: owner["name"], identifier: owner["dni"] && "DNI #{owner['dni']}",
                 detail: owner["percentage"] && "#{number(owner['percentage'])}%", citations:)
    end
  end

  def checks
    case_file.check_runs.map do |check_run|
      CheckLine.new(code: check_run.check_code, label: label("checks", check_run.check_code), outcome: check_run.outcome,
                    outcome_label: check_run.outcome ? label("outcomes", check_run.outcome) : text("labels.in_progress"),
                    reason_code: check_run.reason_code,
                    citations: case_file.evidence(check_run).map { it.is_a?(Document) ? cite_document(it) : cite(it) }.uniq)
    end
  end

  def history = case_file.history

  def event(event)
    case event[:type]
    when "status_changed" then text("events.status_changed", status: label("statuses", event[:status]))
    when "decision" then text("events.decision", outcome: label("statuses", event[:outcome]), basis: decision_basis(event))
    when "review"
      text("events.review", reviewer: event[:reviewer], channel: event[:channel], reason: event[:reason],
                            action: label("review_actions", event[:action]))
    when "rfi_opened" then text("events.rfi_opened", rfi: event[:rfi_id], items: event[:items].join(", "))
    when "rfi_answered" then text("events.rfi_answered", count: event[:document_ids].size)
    when "rfi_expired" then text("events.rfi_expired")
    end
  end

  def time(value)
    value = Time.zone.parse(value) if value.is_a?(String)
    value.utc.strftime(texts.fetch("time_format"))
  end

  private

  def check_run(code) = case_file.check_runs.find { it.check_code == code }

  def ownership_passed? = check_run("ownership")&.outcome == "pass"

  # This case's documents tied to the company.
  def tied_documents
    @tied_documents ||= begin
      authorization = check_run("applicant_authorization")
      signals = authorization ? case_file.signals(authorization) : {}
      case_file.documents.select do |document|
        signal, state = TYING_SIGNALS[document.document_type]
        signal.nil? || signals[signal] == state
      end.to_set(&:id)
    end
  end

  def verified?(fact) = fact.document_id.nil? || tied_documents.include?(fact.document_id)

  # The latest verified fact from each source, oldest first.
  def verified_facts(field)
    profile_field = case_file.fields[field] or return []
    facts = profile_field.values.flat_map(&:facts).select { verified?(it) }
    facts.group_by { case_file.profile.source_of(it) }.values.map { it.max_by { [ it.observed_at, it.recorded_at ] } }
         .sort_by { [ it.observed_at, it.recorded_at ] }
  end

  def conflict?(field, facts)
    facts.map { EntityProfile::NAME_FIELDS.include?(field) ? Dossier::Names.normalize(it.value) : it.value }.uniq.size > 1
  end

  def superseded?(field) = DEBT_FIELDS.include?(field) && case_file.fields["credit.reported"]&.value == false

  def decision_basis(event)
    basis = "#{event[:rule_pack]}, #{event[:policy_id]} v#{event[:policy_version]}"
    event[:blockers].present? ? "#{basis}; #{text('events.blockers', blockers: event[:blockers].join(', '))}" : basis
  end

  def person(edge)
    relationship = edge.relationship
    Person.new(name: relationship.name, identifier: edge.holder.primary_identifier, detail: person_detail(edge),
               citations: [ cite(relationship.fact) ])
  end

  def person_detail(edge)
    relationship = edge.relationship
    indirect = if edge.depth > 1 && relationship.kind == "owner"
      share = edge.indirect_share
      share ? text("labels.indirect", company: edge.path.last, share: number(share * 100)) : text("labels.indirect_unknown", company: edge.path.last)
    end
    [ relationship.role, relationship.percentage && text("labels.share", share: number(relationship.percentage)), indirect,
      Array(relationship.powers).join(", ").presence,
      relationship.valid_to && text("labels.until", date: relationship.valid_to.strftime(texts.fetch("date_format"))) ]
      .compact_blank.join(" · ")
  end

  # A document fact was read when its document was extracted, which can be well after the upload.
  def cite(fact)
    return cite_source(fact) unless fact.document_id

    document = case_file.documents.find { it.id == fact.document_id } || Document.without_content.find_by(id: fact.document_id)
    page = fact.cited_span["page"]
    reference = [ document&.public_id, (page && text("labels.page", page:)) ].compact.join(", ")
    Citation.new(source: text("labels.document", type: label("documents", document&.document_type)),
                 observed_at: document&.settled_at || fact.observed_at, reference:)
  end

  def cite_source(fact)
    Citation.new(source: fact.source.split(",").map { label("sources", it) }.join(", "), observed_at: fact.observed_at,
                 reference: fact.snapshot_sha256 && "SHA-256 #{fact.snapshot_sha256.first(16)}")
  end

  def cite_document(document)
    Citation.new(source: text("labels.document", type: label("documents", document.document_type)),
                 observed_at: document.settled_at || document.created_at,
                 reference: "#{document.public_id}, SHA-256 #{document.sha256.first(16)}")
  end

  def format_value(field, value)
    case value
    when true, false then label("booleans", value.to_s)
    when Numeric then number(value)
    when /\A\d{4}-\d{2}-\d{2}\z/ then date(value)
    else texts.dig("values", field, value.to_s) || value.to_s
    end
  end

  def date(value)
    Date.iso8601(value).strftime(texts.fetch("date_format"))
  rescue Date::Error
    value
  end

  # Integers print exactly; fractions to two decimals.
  def number(value)
    unless value.is_a?(Integer)
      value = value.to_d.round(2)
      value = value.frac.zero? ? value.to_i : value.to_s("F")
    end
    ActiveSupport::NumberHelper.number_to_delimited(value, delimiter: texts.dig("number", "delimiter"),
                                                           separator: texts.dig("number", "separator"))
  end
end
