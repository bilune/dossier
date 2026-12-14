module ErrorRendering
  extend ActiveSupport::Concern

  included do
    rescue_from ActiveRecord::RecordNotFound do
      render_error(:not_found, "not_found", "resource not found")
    end
  end

  private

  def render_error(status, code, message, fields: nil)
    error = { code:, message:, fields: }.compact
    render json: { error: }, status:
  end

  def render_invalid(record)
    fields = record.errors.map { |error| { field: error.attribute.to_s, code: error.type.to_s, message: error.message } }
    render_error(:unprocessable_content, "invalid_request", "the request has invalid fields", fields:)
  end
end
