module Derivations
  # Independent signals that the applicant really acts for the company (argentina.md §2.7): the
  # officer match, the customer's identity verification of the applicant and a bank account the
  # company holds.
  module ControlProof
    def self.call(context)
      submission = context.submission
      dni = Derivations.dni(submission.applicant&.dig("dni"))
      verification = submission.identity_verification
      account = submission.bank_account
      signals = {
        "officer_match" => !dni.nil? && ApplicantAuthorization.officer_match?(context, dni),
        "identity_verified" => !dni.nil? && verification&.dig("result") == "match" && Derivations.dni(verification["dni"]) == dni,
        "bank_account_titular" => account&.dig("result") == "match" && account["titular_cuit"] == submission.tax_id
      }
      count = signals.values.count(true)
      signals.merge("signal_count" => count, "strength" => if count >= 2 then "strong" elsif count == 1 then "single" else "none" end)
    end
  end
end
