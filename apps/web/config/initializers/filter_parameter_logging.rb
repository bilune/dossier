Rails.application.config.filter_parameters += [
  :passw, :email, :secret, :token, :_key, :crypt, :salt, :certificate, :otp,
  :cuit, :cuil, :dni, :tax_id, :national_id, :document_number, :name, :birth_date, :address,
  :response_body, :payload, :url, :identifiers, :subject, :value, :country_ext, :result,
  :extraction, :validation, :content, :inputs, :checks, :primary_identifier, :document_span, :role, :powers, :beneficial_owners,
  :applicant, :identity_verification, :bank_account, :reason, :reviewer
]
