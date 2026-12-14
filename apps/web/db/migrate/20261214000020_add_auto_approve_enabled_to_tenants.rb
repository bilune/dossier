# Auto-approve stays off per customer until audited precision allows it (ADR 0007); a policy that
# auto-approves can only be requested by a tenant enabled here.
class AddAutoApproveEnabledToTenants < ActiveRecord::Migration[8.1]
  def change
    add_column :tenants, :auto_approve_enabled, :boolean, null: false, default: false
  end
end
