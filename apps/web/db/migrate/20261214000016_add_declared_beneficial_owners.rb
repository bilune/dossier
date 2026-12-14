# The applicant's declaration of beneficial owners (#23); null when nothing was declared.
class AddDeclaredBeneficialOwners < ActiveRecord::Migration[8.1]
  def change
    add_column :submissions, :declared_beneficial_owners, :jsonb
  end
end
