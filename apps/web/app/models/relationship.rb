# A scoped graph edge derived from one fact (c4.md §5.1): a person or company holding a role, an
# ownership share or a power of attorney in a company.
class Relationship < ApplicationRecord
  KINDS = %w[officer owner attorney].freeze

  # Tenants are not readable under the API role, so the foreign key alone guards this reference.
  belongs_to :tenant, optional: true
  belongs_to :entity
  belongs_to :fact

  scope :visible_to, ->(tenant_id) { where(scope: "public").or(where(tenant_id:)) }

  def holder = holder_type == "person" ? Person.find(holder_id) : Entity.find(holder_id)
end
