module ConsoleHelper
  STATUS_TONES = { "approved" => "good", "rejected" => "bad", "needs_review" => "warn", "pending_rfi" => "warn" }.freeze
  OUTCOME_TONES = { "pass" => "good", "fail" => "bad", "warn" => "warn", "unverified" => "warn" }.freeze

  def current_reviewer_signed_in? = respond_to?(:current_reviewer) && current_reviewer.present?

  def status_badge(status) = badge(status.to_s.humanize, STATUS_TONES[status])

  def outcome_badge(outcome) = badge(outcome || "running", OUTCOME_TONES[outcome])

  def badge(text, tone) = tag.span(text, class: [ "badge", tone && "badge-#{tone}" ])

  def timestamp(time)
    return tag.span("–", class: "muted") unless time

    time = Time.zone.parse(time) if time.is_a?(String)
    tag.time(time.utc.strftime("%Y-%m-%d %H:%M:%S UTC"), datetime: time.utc.iso8601)
  end

  def percentage(value) = value && "#{format('%.2f', value.to_f).sub(/\.?0+\z/, '')}%"

  def indirect_percentage(share) = share && percentage(share * 100)

  # Recorded inputs are JSON: scalars print as text, lists of records as tables, records as nested
  # definition lists.
  def json_value(value)
    case value
    when Hash then value.empty? ? tag.span("none", class: "muted") : json_record(value)
    when Array then json_list(value)
    when nil then tag.span("none", class: "muted")
    when true, false then value ? "yes" : "no"
    else value.to_s
    end
  end

  def json_record(record)
    tag.dl(class: "kv") do
      safe_join(record.map { |key, value| tag.dt(key.to_s.humanize) + tag.dd(json_value(value)) })
    end
  end

  def json_list(list)
    return tag.span("none", class: "muted") if list.empty?
    return safe_join(list.map { json_value(it) }, ", ") unless list.all?(Hash)

    columns = list.flat_map(&:keys).uniq
    tag.table(class: "table table-compact") do
      tag.thead(tag.tr(safe_join(columns.map { tag.th(it.to_s.humanize) }))) +
        tag.tbody(safe_join(list.map { |row| tag.tr(safe_join(columns.map { tag.td(json_value(row[it])) })) }))
    end
  end

  def document_label(document) = "#{document.document_type.humanize} (#{document.public_id.last(6)})"

  def fact_label(fact, document_type = nil)
    source = document_type ? "#{document_type.humanize} document" : fact.source
    "#{fact.field}: #{fact_value(fact.value)} · #{source}"
  end

  def fact_value(value)
    case value
    when Hash, Array then value.to_json.truncate(80)
    else value.to_s
    end
  end
end
