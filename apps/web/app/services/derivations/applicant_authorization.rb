module Derivations
  # Whether the applicant may act for the company (argentina.md §1.2): a representative officer in
  # force in the company's acta, corroborated by IGJ unless the company is known to be registered
  # elsewhere, or an attorney named in a poder the company granted, in force, with sufficient powers,
  # signed by a representative officer in office when it was granted.
  module ApplicantAuthorization
    def self.call(context)
      dni = applicant_dni(context) or return { "applicant" => "missing" }

      officer = officer_state(context, dni)
      {
        "applicant" => "present",
        "acta" => acta_state(context),
        "officer" => officer,
        "officer_match" => officer_match?(context, dni, officer),
        "registry" => registry(context),
        "registry_corroborated" => corroborated?(context, dni),
        "attorney" => attorney_state(context, dni)
      }
    end

    # Control proof's first signal: the applicant is a representative officer in force, and IGJ
    # lists them unless the company is known to be registered elsewhere.
    def self.officer_match?(context, dni, officer = officer_state(context, dni))
      officer == "in_force" && (registry(context) == "other" || corroborated?(context, dni))
    end

    # Whether the officer match needs IGJ's answer about the applicant.
    def self.needs_registry?(context, dni) = officer_state(context, dni) == "in_force" && registry(context) != "other"

    def self.applicant_dni(context) = Derivations.dni(context.submission.applicant&.dig("dni"))

    def self.officer_state(context, dni)
      date = context.submission.reference_date
      states = representatives(context).select { Derivations.dni(it["dni"]) == dni }.map { mandate_state(it, date) }
      %w[in_force expired not_started dates_unknown].find { states.include?(it) } || "none"
    end

    # An end before the date is conclusive on its own; being in force needs both ends.
    def self.mandate_state(officer, date)
      start = Derivations.parse_date(officer["mandate_start"])
      finish = Derivations.parse_date(officer["mandate_end"])
      return "dates_unknown" unless date
      return "expired" if finish && finish < date
      return "dates_unknown" unless start && finish

      start > date ? "not_started" : "in_force"
    end

    # The acta counts only when its grounded company name is the company's, as the constancia binds it
    # to the CUIT; without that name nothing can be compared.
    def self.acta_state(context)
      acta = context.extracted("acta_designacion_autoridades") or return "missing"
      return "company_unknown" unless CasePeople.company_name(context)

      company_name?(context, Derivations.value(acta, "legal_name")) ? "matches" : "mismatch"
    end

    # Alternates (suplentes) only act when a titular is missing, so they do not represent the company.
    def self.representatives(context)
      return [] unless acta_state(context) == "matches"

      roles = context.params.fetch("representative_roles")
      officers = Derivations.list(context.extracted("acta_designacion_autoridades"), "officers")
      officers.select { roles.include?(it["role"].to_s.strip.upcase) }
    end

    # igj, other, or unknown when the estatuto names neither registry nor jurisdiction.
    def self.registry(context)
      estatuto = context.extracted("estatuto")
      values = [ Derivations.value(estatuto, "registry"), Derivations.value(estatuto, "jurisdiction") ].grep(String)
      return "unknown" if values.none? { Dossier::Names.tokens(it).any? }

      words = " #{Dossier::Names.tokens(values.join(' ')).join(' ')} "
      context.params.fetch("igj_markers").any? { words.include?(" #{Dossier::Names.tokens(it).join(' ')} ") } ? "igj" : "other"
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

      granted_by_company?(context, poder) ? "valid" : "grantor_unverified"
    end

    # In force from a grounded grant date on or before the reference date; the pipeline reads a poder
    # without `valid_until` as granted for an indefinite term.
    def self.validity(poder, date)
      granted_on = Derivations.parse_date(Derivations.value(poder, "granted_on"))
      return "validity_unknown" unless granted_on && date && granted_on <= date

      field = poder.extraction.dig("fields", "valid_until")
      return "in_force" if field.nil? || field["status"] == "absent" || (field["status"] == "grounded" && field["value"].nil?)

      valid_until = Derivations.parse_date(field["value"]) if field["status"] == "grounded"
      return "validity_unknown" unless valid_until

      valid_until >= date ? "in_force" : "expired"
    end

    # The company is the grantor (its CUIT, else its name, grounded in the poder) and the signer was a
    # representative officer when the poder was granted.
    def self.granted_by_company?(context, poder)
      grantor_cuit = Derivations.value(poder, "grantor_cuit")
      company = grantor_cuit ? grantor_cuit.to_s == context.submission.tax_id : company_name?(context, Derivations.value(poder, "grantor"))
      granted_on = Derivations.parse_date(Derivations.value(poder, "granted_on"))
      signer = Derivations.value(poder, "signed_by")
      return false unless company && granted_on && signer.is_a?(String)

      representatives(context).any? { mandate_state(it, granted_on) == "in_force" && Dossier::Names.score(it["name"].to_s, signer) >= 0.9 }
    end

    # The same name, not one contained in the other: PAMPA SUR is another company than PAMPA SUR
    # LOGISTICA.
    def self.company_name?(context, name)
      company = CasePeople.company_name(context)
      company && name.is_a?(String) && Dossier::Names.score(company, name) == Dossier::Names::EQUAL
    end
    private_class_method :applicant_dni, :officer_state, :mandate_state, :acta_state, :representatives, :registry,
                         :corroborated?, :attorney_state, :validity, :granted_by_company?, :company_name?
  end
end
