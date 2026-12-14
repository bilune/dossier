class IdempotencyKey < ApplicationRecord
  belongs_to :tenant

  # Inserts the key or returns nil when it already exists. A concurrent request with the same key
  # blocks on the unique index until the first one commits, so it then finds the stored response.
  def self.claim(tenant:, key:, request_digest:)
    id = insert({ tenant_id: tenant.id, key:, request_digest: }, unique_by: %i[tenant_id key], returning: :id).rows.dig(0, 0)
    find(id) if id
  end
end
