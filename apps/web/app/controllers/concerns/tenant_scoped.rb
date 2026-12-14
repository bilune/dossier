# Runs each authenticated action in a transaction as the legajo_api role with app.tenant_id set,
# so row-level security limits every query to the caller's tenant.
module TenantScoped
  extend ActiveSupport::Concern

  included do
    around_action :scope_to_tenant
  end

  private

  def scope_to_tenant(&action)
    Legajo::TenantScope.within(current_tenant.id, &action)
  end
end
