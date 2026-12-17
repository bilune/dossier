module Console
  # The review console: server-rendered pages for a tenant's reviewers. A reviewer signs in with an
  # API key of the tenant; every page runs in that tenant's scope, so row-level security limits it
  # exactly as it limits the API.
  class BaseController < ApplicationController
    layout "console"

    before_action :require_reviewer
    around_action :scope_to_tenant
    helper_method :current_reviewer

    rescue_from ActiveRecord::RecordNotFound do
      render "console/not_found", status: :not_found
    end

    attr_reader :current_tenant, :current_reviewer

    private

    # The key is checked on every request, so revoking it ends the session.
    def require_reviewer
      signed_in = session[:console].to_h
      key = ApiKey.active.find_by(id: signed_in["api_key_id"])
      return redirect_to(console_sign_in_path) unless key && signed_in["reviewer"].present?

      @current_tenant = key.tenant
      @current_reviewer = signed_in["reviewer"]
    end

    def scope_to_tenant(&action)
      Dossier::TenantScope.within(current_tenant.id, &action)
    end

    def find_submission(id) = Submission.find_by_public_id!(id)
  end
end
