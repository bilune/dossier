module ReportsHelper
  REVIEW_ACTIONS = { "approve" => "aprobó", "reject" => "rechazó", "request_information" => "solicitó información" }.freeze

  def report_time(time)
    time = Time.zone.parse(time) if time.is_a?(String)
    time.utc.strftime("%d/%m/%Y %H:%M UTC")
  end

  def report_event(event, texts)
    status = ->(value) { texts.dig("statuses", value) || value }
    case event[:type]
    when "status_changed" then "Estado: #{status.(event[:status])}"
    when "decision" then report_decision(event, status.(event[:outcome]))
    when "review"
      "Revisión de #{event[:reviewer]} (#{event[:channel]}): #{REVIEW_ACTIONS.fetch(event[:action])}. Motivo: #{event[:reason]}"
    when "rfi_opened" then "Solicitud de información #{event[:rfi_id]}: #{event[:items].join(', ')}"
    when "rfi_answered" then "Respuesta a la solicitud con #{event[:document_ids].size} documento(s)"
    when "rfi_expired" then "Solicitud de información vencida"
    end
  end

  private

  def report_decision(event, outcome)
    basis = "#{event[:rule_pack]}, #{event[:policy_id]} v#{event[:policy_version]}"
    basis += "; motivos: #{event[:blockers].join(', ')}" if event[:blockers].present?
    "Decisión automática: #{outcome} (#{basis})"
  end
end
