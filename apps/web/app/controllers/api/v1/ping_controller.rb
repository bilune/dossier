module Api
  module V1
    class PingController < BaseController
      def show
        render json: { status: "ok", tenant_id: current_tenant.id }
      end
    end
  end
end
