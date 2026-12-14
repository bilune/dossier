module Api
  module V1
    class BaseController < ActionController::API
      include ApiKeyAuthentication
      include TenantScoped
    end
  end
end
