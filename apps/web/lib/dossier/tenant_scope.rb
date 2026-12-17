module Dossier
  module TenantScope
    ROLE = "dossier_api".freeze

    class NestedScopeError < StandardError; end

    # The settings are transaction-local. They are also reset explicitly on success, because inside
    # an enclosing transaction (tests) a released savepoint would keep them alive; on failure the
    # rollback reverts them. Nesting is refused: the reset would drop the enclosing scope.
    def self.within(tenant_id)
      raise NestedScopeError, "already inside a tenant scope" if active?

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

    def self.active?
      ActiveRecord::Base.connection.select_value("SELECT current_user") == ROLE
    end
  end
end
