module Derivations
  # Whether the applicant may act for the company (argentina.md §1.2): a representative officer in
  # force in the acta, corroborated by IGJ where the company is registered there, or an attorney named
  # in a poder in force, with sufficient powers, signed by a representative officer in office when it
  # was granted.
  module ApplicantAuthorization
    def self.call(context)
      dni = applicant_dni(context) or return { "applicant" => "missing" }

      officer = officer_state(context, dni)
      {
        "applicant" => "present",
        "officer" => officer,
        "officer_match" => officer_match?(context, dni, officer),
        "registry_applies" => registry_applies?(context),
        "registry_corroborated" => corroborated?(context, dni),
        "attorney" => attorney_state(context, dni)
      }
    end

    # Control proof's first signal: the applicant is a representative officer in force, and IGJ
    # lists them where it applies.
    def self.officer_match?(context, dni, officer = officer_state(context, dni))
      officer == "in_force" && (!registry_applies?(context) || corroborated?(context, dni))
    end

    def self.applicant_dni(context) = Derivations.dni(context.submission.applicant&.dig("dni"))

    def self.officer_state(context, dni)
      mine = representatives(context).select { Derivations.dni(it["dni"]) == dni }
      return "none" if mine.empty?

      mine.any? { Derivations.in_force?(it, context.submission.reference_date) } ? "in_force" : "expired"
    end

    # Alternates (suplentes) only act when a titular is missing, so they do not represent the company.
    def self.representatives(context)
      acta = context.extracted("acta_designacion_autoridades") or return []
      roles = context.params.fetch("representative_roles")
      Derivations.list(acta, "officers").select { roles.include?(it["role"].to_s.strip.upcase) }
    end

    def self.registry_applies?(context)
      estatuto = context.extracted("estatuto")
      text = [ Derivations.value(estatuto, "registry"), Derivations.value(estatuto, "jurisdiction") ].join(" ")
      words = " #{Legajo::Names.tokens(text).join(' ')} "
      context.params.fetch("igj_markers").any? { words.include?(" #{Legajo::Names.tokens(it).join(' ')} ") }
    end

    def self.corroborated?(context, dni)
      roles = context.params.fetch("representative_roles")
      facts = context.inputs.dig("person.roles", "facts") || []
      facts.any? do |fact|
        value = fact["value"]
        fact["field"] == "person.role" && value.is_a?(Hash) && value["company_cuit"] == context.submission.tax_id &&
          Array(value["roles"]).any? { roles.include?(it.to_s.strip.upcase) }
      end
    end

    def self.attorney_state(context, dni)
      poder = context.extracted("poder") or return "none"
      return "none" unless Derivations.list(poder, "attorneys").any? { Derivations.dni(it["dni"]) == dni }

      validity = validity(poder, context.submission.reference_date)
      return validity unless validity == "in_force"

      powers = Derivations.list(poder, "powers").pluck("power")
      return "insufficient_powers" unless powers.intersect?(context.params.fetch("sufficient_powers"))

      granted_by_representative?(context, poder) ? "valid" : "grantor_unverified"
    end

    # The pipeline reads a poder without `valid_until` as granted for an indefinite term.
    def self.validity(poder, date)
      field = poder.extraction.dig("fields", "valid_until")
      return "in_force" if field.nil? || field["status"] == "absent" || (field["status"] == "grounded" && field["value"].nil?)

      valid_until = Derivations.parse_date(field["value"]) if field["status"] == "grounded"
      return "validity_unknown" unless valid_until

      valid_until >= date ? "in_force" : "expired"
    end

    def self.granted_by_representative?(context, poder)
      granted_on = Derivations.parse_date(Derivations.value(poder, "granted_on"))
      signer = Derivations.value(poder, "signed_by")
      grantor_cuit = Derivations.value(poder, "grantor_cuit")
      return false if !granted_on || !signer.is_a?(String) || (grantor_cuit && grantor_cuit.to_s != context.submission.tax_id)

      representatives(context).any? { Derivations.in_force?(it, granted_on) && Legajo::Names.score(it["name"].to_s, signer) >= 0.9 }
    end
    private_class_method :applicant_dni, :officer_state, :representatives, :registry_applies?, :corroborated?, :attorney_state,
                         :validity, :granted_by_representative?
  end
end
