module Api
  module V1
    class WebhookEndpointsController < BaseController
      include RequestContract

      idempotent :create

      def create
        body, contract_errors = contract_body("WebhookEndpointCreate")
        return if performed?

        endpoint = current_tenant.webhook_endpoints.new(body.slice("url"))
        return render_invalid(endpoint, contract_errors) if contract_errors.any? || !endpoint.save

        render json: WebhookEndpointSerializer.call(endpoint, include_secret: true), status: :created
      end
    end
  end
end
