# The applicant and the evidence the customer supplies about them (#24); null when not sent.
class AddApplicantEvidence < ActiveRecord::Migration[8.1]
  def change
    add_column :submissions, :applicant, :jsonb
    add_column :submissions, :identity_verification, :jsonb
    add_column :submissions, :bank_account, :jsonb
  end
end
