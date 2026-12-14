module Legajo
  module TenantScope
    ROLE = "legajo_api".freeze

    # The settings are transaction-local. They are also reset explicitly on success, because inside
    # an enclosing transaction (tests, nested calls) a released savepoint would keep them alive; on
    # failure the rollback reverts them.
    def self.within(tenant_id)
      ActiveRecord::Base.transaction(requires_new: true) do
        connection = ActiveRecord::Base.connection
        connection.execute("SET LOCAL ROLE #{ROLE}")
        connection.exec_query("SELECT set_config('app.tenant_id', $1, true)", "TenantScope", [ tenant_id.to_s ])
        result = yield
        connection.execute("RESET ROLE")
        connection.exec_query("SELECT set_config('app.tenant_id', '', true)", "TenantScope")
        result
      end
    end
  end
end
