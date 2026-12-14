# Append-only assertion with provenance (ADR 0003). Public facts are shared across tenants; tenant
# facts carry the owning tenant.
class Fact < ApplicationRecord
  belongs_to :connector_task, optional: true
  belongs_to :document, optional: true

  scope :visible_to, ->(tenant_id) { where(scope: "public").or(where(tenant_id:)) }

  def scheme_and_value = subject.split(":", 2)

  def self.subject_key(scheme, value) = "#{scheme}:#{value}"
end
