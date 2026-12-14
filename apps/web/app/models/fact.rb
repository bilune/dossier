# Append-only assertion with provenance (ADR 0003). Public facts are shared across tenants; tenant
# facts carry the owning tenant.
class Fact < ApplicationRecord
  belongs_to :connector_task, optional: true
  belongs_to :document, optional: true

  scope :visible_to, ->(tenant_id) { where(scope: "public").or(where(tenant_id:)) }

  def scheme_and_value = subject.split(":", 2)

  # The span a document fact cites: its own, or for a fact read from a list of a document, the first
  # item field's.
  def cited_span
    span = document_span.to_h
    span["page"] ? span : span.values.flatten.find { it.is_a?(Hash) && it["page"] } || {}
  end

  def self.subject_key(scheme, value) = "#{scheme}:#{value}"
end
