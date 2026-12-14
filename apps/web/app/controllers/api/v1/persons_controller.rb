module Api
  module V1
    # The query API over people (c4.md §5.2), scoped like EntitiesController.
    class PersonsController < BaseController
      before_action :load_person

      def show
        render json: NodeSerializer.profile(EntityProfile.for(@person, tenant_id: current_tenant.id))
      end

      # The companies where the person appears in the current listing of a source.
      def roles
        graph = EntityRelationships.new(current_tenant.id)
        listed = listed_names
        entity_ids = Relationship.visible_to(current_tenant.id).where(holder_type: "person", holder_id: @person.id).distinct.pluck(:entity_id)
        data = Entity.where(id: entity_ids).order(:primary_identifier).flat_map do |entity|
          name = EntityProfile.for(entity, tenant_id: current_tenant.id).fields.find { it.field == "entity.legal_name" }&.value
          graph.current(entity).select { it.holder_type == "person" && it.holder_id == @person.id }
               .map { NodeSerializer.role(entity, name || listed[entity.primary_identifier], it, graph) }
        end
        render json: { data: }
      end

      private

      # The company names the person's IGJ role lookups list, for companies known by nothing else.
      def listed_names
        subjects = EntityProfile.for(@person, tenant_id: current_tenant.id).subjects
        facts = Fact.visible_to(current_tenant.id).where(subject: subjects, field: "person.role").order(:observed_at)
        facts.each_with_object({}) do |fact, names|
          value = fact.value
          next unless value.is_a?(Hash) && value["company_name"].is_a?(String)

          key = EntityResolver.primary_key("ar.cuit", value["company_cuit"].to_s)
          names[key] = value["company_name"] if key
        end
      end

      def load_person
        @person = EntityProfile.find(params[:id], type: "person", tenant_id: current_tenant.id)
        render_error(:not_found, "not_found", "resource not found") unless @person
      end
    end
  end
end
