module Api
  module V1
    class BaseController < ActionController::API
      include ApiKeyAuthentication
      include TenantScoped
      include ErrorRendering
      include Idempotent
    end
  end
end
