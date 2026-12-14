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

  # Fields that already failed the contract are reported once, with the contract's error.
  def render_invalid(record, contract_errors = [])
    record.validate
    failed = contract_errors.pluck(:field)
    fields = contract_errors + record.errors.filter_map do |error|
      { field: error.attribute.to_s, code: error.type.to_s, message: error.message } if failed.exclude?(error.attribute.to_s)
    end
    render_error(:unprocessable_content, "invalid_request", "the request has invalid fields", fields:)
  end
end
