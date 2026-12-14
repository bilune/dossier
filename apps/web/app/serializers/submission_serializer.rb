module SubmissionSerializer
  def self.call(submission)
    {
      id: submission.public_id,
      status: submission.status,
      country_code: submission.country_code,
      tax_id: submission.tax_id,
      external_id: submission.external_id,
      policy_id: submission.policy_id,
      declared_beneficial_owners: submission.declared_beneficial_owners,
      applicant: submission.applicant,
      identity_verification: submission.identity_verification,
      bank_account: submission.bank_account,
      rfi: (rfi(submission.rfis.open.first) if submission.status == "pending_rfi"),
      created_at: submission.created_at.iso8601(6),
      updated_at: submission.updated_at.iso8601(6)
    }
  end

  def self.rfi(rfi)
    rfi && { id: rfi.public_id, items: rfi.items, expires_at: rfi.expires_at.iso8601(6) }
  end
  private_class_method :rfi
end
