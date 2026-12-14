module ApiKeyAuthentication
  extend ActiveSupport::Concern

  HEADER = "apiKey".freeze

  included do
    before_action :authenticate_api_key!
    attr_reader :current_tenant
  end

  private

  def authenticate_api_key!
    key = ApiKey.authenticate(request.headers[HEADER])
    return render_unauthorized unless key

    @current_tenant = key.tenant
  end

  def render_unauthorized
    render json: { error: { code: "unauthorized", message: "missing or invalid API key" } }, status: :unauthorized
  end
end
