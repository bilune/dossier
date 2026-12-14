# A party named without an identifier whose name matches a person already related to the company:
# proposed for a reviewer, never merged.
class ResolutionProposal < ApplicationRecord
  # Tenants are not readable under the API role, so the foreign key alone guards this reference.
  belongs_to :tenant, optional: true
  belongs_to :entity
  belongs_to :person
  belongs_to :fact
end
