# Validates JSON request bodies against the schemas in contracts/openapi/v1.yaml before any type
# coercion (ADR 0012), so a body that breaks the contract never reaches a model.
module RequestContract
  DOCUMENT = JSONSchemer.openapi(
    YAML.load_file(Rails.application.config.x.repository_root.join("contracts/openapi/v1.yaml"))
  )
  CODES = { "required" => "required", "maxLength" => "too_long" }.freeze
  MESSAGES = { "required" => "is required", "too_long" => "is too long", "invalid_type" => "has the wrong type" }.freeze

  private

  # Returns the parsed body when it matches the schema; otherwise renders 422 and returns nil.
  def contract_body(schema_name)
    body = JSON.parse(request.raw_post.presence || "{}")
    fields = DOCUMENT.schema(schema_name).validate(body).flat_map { |error| field_errors(error) }
    return body if fields.empty?

    render_error(:unprocessable_content, "invalid_request", "the request has invalid fields", fields:)
    nil
  rescue JSON::ParserError
    render_error(:unprocessable_content, "invalid_request", "the body is not valid JSON")
    nil
  end

  def field_errors(error)
    code = CODES.fetch(error["type"], "invalid_type")
    names = error.dig("details", "missing_keys") || [ error["data_pointer"].delete_prefix("/").split("/").first || "body" ]
    names.map { |field| { field:, code:, message: MESSAGES.fetch(code) } }
  end
end
