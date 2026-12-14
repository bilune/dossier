module Derivations
  # Beneficial owners from the share register (argentina.md §2.5): shares multiply along corporate
  # holders, resolved through the owner relationships the tenant can see for them, and add across
  # paths. A foreign company stops the chain; a cycle, or a holder without identifier, percentage or
  # known owners, leaves it incomplete. Persons at or above the policy threshold are the beneficial
  # owners; with none, the officers in force are the senior managing officials.
  module Ownership
    MAX_DEPTH = 5
    # A corporate holder's known owners must account for its whole capital, give or take rounding.
    CAPITAL_TOLERANCE = Rational(1, 2)

    Holder = Data.define(:key, :name, :percentage) do
      def person? = key&.start_with?("ar.dni:")
      def identifier = key&.split(":", 2)&.last
    end

    def self.call(context)
      register = context.extracted("registro_acciones")
      walk = Walk.new(context.submission.tenant_id, context.params.fetch("foreign_cuit_prefixes"))
      walk.call(register_holders(register), 1, [ Fact.subject_key("ar.cuit", context.submission.tax_id) ], 0) if register

      threshold = Rational(context.policy.parameters.fetch("ownership_threshold").to_s)
      owners = walk.persons.select { |_, person| person[:share] * 100 >= threshold }.sort.map do |dni, person|
        { "dni" => dni, "name" => person[:name], "percentage" => (person[:share] * 100).round(4).to_f }
      end
      officials = owners.empty? ? senior_managing_officials(context) : []
      declared = context.submission.declared_beneficial_owners
      {
        "register" => register ? "extracted" : "missing",
        "beneficial_owners" => owners,
        "senior_managing_officials" => officials,
        "foreign_owners" => walk.foreign,
        "incomplete_holders" => walk.incomplete,
        "natural_person_identified" => owners.any? || officials.any?,
        "declaration" => declared.nil? ? "missing" : "present",
        "declaration_matches" => !declared.nil? && declared.filter_map { Derivations.dni(it["dni"]) }.sort == owners.pluck("dni"),
        "supporting_documents" => walk.supporting_documents
      }
    end

    def self.register_holders(register)
      return [] unless register

      Derivations.list(register, "holders").map do |row|
        scheme = { "dni" => "ar.dni", "cuit" => "ar.cuit", "cuil" => "ar.cuil" }[row["id_type"]]
        key = EntityResolver.primary_key(scheme, row["id"].to_s) if scheme
        Holder.new(key:, name: row["name"], percentage: (Rational(row["percentage"].to_s) if row["percentage"].is_a?(Numeric)))
      end
    end

    def self.senior_managing_officials(context)
      acta = context.extracted("acta_designacion_autoridades") or return []
      Derivations.list(acta, "officers").select { Derivations.in_force?(it, context.submission.reference_date) }.filter_map do |officer|
        dni = Derivations.dni(officer["dni"]) or next
        { "dni" => dni, "name" => officer["name"], "role" => officer["role"] }
      end
    end

    class Walk
      attr_reader :persons, :foreign, :incomplete, :supporting_documents

      def initialize(tenant_id, foreign_prefixes)
        @tenant_id = tenant_id
        @foreign_prefixes = foreign_prefixes
        @persons = Hash.new { |hash, dni| hash[dni] = { share: 0, name: nil } }
        @foreign = []
        @incomplete = []
        @supporting_documents = []
      end

      def call(holders, factor, path, depth)
        holders.each do |holder|
          next @incomplete << (holder.name || holder.identifier) if holder.key.nil? || holder.percentage.nil?

          share = factor * holder.percentage / 100
          if holder.person?
            @persons[holder.identifier][:share] += share
            @persons[holder.identifier][:name] ||= holder.name
          elsif @foreign_prefixes.include?(holder.identifier[0, 2])
            @foreign << holder.identifier
          elsif path.include?(holder.key) || depth + 1 >= MAX_DEPTH
            @incomplete << holder.identifier
          else
            owners, complete = known_owners(holder)
            @incomplete << holder.identifier unless complete
            call(owners, share, path + [ holder.key ], depth + 1)
          end
        end
      end

      private

      # The owners listed by the latest register the tenant can see for the company, and whether they
      # are all identified and account for its whole capital. A row without identifier has no
      # relationship, so it makes the register incomplete.
      def known_owners(holder)
        facts = Fact.visible_to(@tenant_id).where(subject: holder.key, field: "entity.owner").to_a
        latest = facts.group_by { it.document_id || it.id }.values.max_by { |group| group.map(&:observed_at).max }
        return [ [], false ] unless latest

        @supporting_documents.concat(supporting(latest))
        rows = Relationship.visible_to(@tenant_id).where(fact_id: latest.map(&:id), kind: "owner").to_a
        owners = rows.map do |row|
          node = row.holder_type == "person" ? Person.find(row.holder_id) : Entity.find(row.holder_id)
          Holder.new(key: node.primary_identifier, name: row.name, percentage: row.percentage && Rational(row.percentage.to_s))
        end
        total = owners.sum { it.percentage || 0 }
        [ owners, rows.size == latest.size && (total - 100).abs <= CAPITAL_TOLERANCE ]
      end

      def supporting(facts)
        Document.without_content.where(id: facts.filter_map(&:document_id).uniq).map { { "document_id" => it.public_id, "sha256" => it.sha256 } }
      end
    end
    private_class_method :senior_managing_officials
  end
end
