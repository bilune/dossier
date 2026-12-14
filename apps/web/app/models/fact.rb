# Append-only assertion with provenance (ADR 0003). Public facts are shared across tenants; tenant
# facts carry the owning tenant.
class Fact < ApplicationRecord
  belongs_to :connector_task, optional: true

  def self.subject_key(scheme, value) = "#{scheme}:#{value}"
end
