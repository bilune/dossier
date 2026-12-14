# Validates JSON request bodies against the schemas in contracts/openapi/v1.yaml before any type
# coercion (ADR 0012), so a value that breaks the contract never reaches a model.
module RequestContract
  DOCUMENT = JSONSchemer.openapi(
    YAML.load_file(Rails.application.config.x.repository_root.join("contracts/openapi/v1.yaml"))
  )
  CODES = { "required" => "required", "maxLength" => "too_long" }.freeze
  MESSAGES = { "required" => "is required", "too_long" => "is too long", "invalid_type" => "has the wrong type" }.freeze

  private

  # Returns the body's fields that match the schema and the field errors of the others, or renders
  # 415 or 422 and returns nil when the body is not a JSON object.
  def contract_body(schema_name)
    return refuse(:unsupported_media_type, "unsupported_media_type", "send the body as application/json") unless request.media_type == "application/json"

    body = JSON.parse(request.raw_post.presence || "{}")
    return refuse(:unprocessable_content, "invalid_request", "the body must be a JSON object") unless body.is_a?(Hash)

    errors = DOCUMENT.schema(schema_name).validate(body).flat_map { |error| field_errors(error) }
    [ body.except(*errors.pluck(:field)), errors ]
  rescue JSON::ParserError
    refuse(:unprocessable_content, "invalid_request", "the body is not valid JSON")
  end

  def refuse(...)
    render_error(...)
    nil
  end

  def field_errors(error)
    code = CODES.fetch(error["type"], "invalid_type")
    names = error.dig("details", "missing_keys") || [ error["data_pointer"].delete_prefix("/").split("/").first ]
    names.map { |field| { field:, code:, message: MESSAGES.fetch(code) } }
  end
end
