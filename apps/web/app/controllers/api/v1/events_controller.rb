module Api
  module V1
    class EventsController < BaseController
      idempotent :replay

      def replay
        event = OutboxEvent.find_by_public_id!(params[:id])
        event.schedule_deliveries!
        render json: event.payload, status: :accepted
      end
    end
  end
end
