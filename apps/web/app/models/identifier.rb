# A known identifier of a node, scoped like the fact it was learned from. A person's CUIT is stored as
# `ar.cuil`: both are the same eleven digits around the DNI.
class Identifier < ApplicationRecord
  # Tenants are not readable under the API role, so the foreign key alone guards this reference.
  belongs_to :tenant, optional: true

  scope :visible_to, ->(tenant_id) { where(scope: "public").or(where(tenant_id:)) }

  def subject_key = Fact.subject_key(scheme, value)
end
