module Api
  module V1
    # The query API over companies (c4.md §5.2). Rows come from public scope and the tenant's own:
    # row-level security enforces it, and the services filter the same way.
    class EntitiesController < BaseController
      before_action :load_entity

      def show
        render json: NodeSerializer.profile(EntityProfile.for(@entity, tenant_id: current_tenant.id))
      end

      def relationships
        kind = params[:kind]
        return invalid_param("kind", "must be one of #{Relationship::KINDS.join(', ')}") if kind && Relationship::KINDS.exclude?(kind)

        depth = params[:depth] ? Integer(params[:depth], exception: false) : 1
        return invalid_param("depth", "must be an integer from 1 to #{EntityRelationships::MAX_DEPTH}") unless depth&.between?(1, EntityRelationships::MAX_DEPTH)

        graph = EntityRelationships.new(current_tenant.id)
        render json: { data: graph.edges(@entity, kind:, depth:).map { NodeSerializer.edge(it, graph) } }
      end

      def facts
        subjects = EntityProfile.for(@entity, tenant_id: current_tenant.id).subjects
        facts = Fact.visible_to(current_tenant.id).where(subject: subjects).order(:observed_at, :recorded_at, :id).to_a
        documents = Document.without_content.where(id: facts.filter_map(&:document_id).uniq).index_by(&:id)
        render json: { data: facts.map { NodeSerializer.fact(it, documents) } }
      end

      def changes
        since = since_time or return invalid_param("since", "must be a date-time or the ID of a decided submission")

        before = EntityProfile.for(@entity, tenant_id: current_tenant.id, as_of: since).fields.index_by(&:field)
        after = EntityProfile.for(@entity, tenant_id: current_tenant.id).fields.index_by(&:field)
        data = (before.keys | after.keys).sort.filter_map do |field|
          old, new = before[field]&.value, after[field]&.value
          { field:, before: old, after: new } unless old == new
        end
        render json: { since: since.utc.iso8601(6), data: }
      end

      private

      def load_entity
        @entity = EntityProfile.find(params[:id], type: "entity", tenant_id: current_tenant.id)
        render_error(:not_found, "not_found", "resource not found") unless @entity
      end

      # A submission stands for the moment it was last decided.
      def since_time
        value = params[:since].to_s
        return Submission.find_by_public_id!(value).decisions.maximum(:created_at) if value.start_with?("sub_")

        Time.iso8601(value)
      rescue ArgumentError, ActiveRecord::RecordNotFound
        nil
      end

      def invalid_param(field, message)
        render_error(:unprocessable_content, "invalid_request", "the request has invalid parameters",
                     fields: [ { field:, code: "invalid_value", message: } ])
      end
    end
  end
end
