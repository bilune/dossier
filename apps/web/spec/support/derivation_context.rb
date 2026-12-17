# Runs a derived check's derivation over the submission's current documents and the given connector
# inputs, and evaluates its rules, as CheckEvaluator does once the check settles.
module DerivationContextHelpers
  def derive(check_code, submission, inputs: {})
    pack = Dossier::CountryPack.for("ar")
    check = pack.checks.fetch(check_code)
    documents = check.documents.index_with { Document.current(submission, it) }
    context = Derivations::Context.new(submission:, documents:, inputs:, params: check.params, policy: pack.policy)
    JSON.parse(Derivations.const_get(check.derivation.camelize).call(context).to_json)
  end

  def derived_outcome(check_code, submission, inputs: {})
    signals = derive(check_code, submission, inputs:)
    connector = inputs.transform_values { { "outcome" => "ok" }.merge(it) }
    evaluation = Dossier::CountryPack.for("ar").rule_pack.evaluate(check_code, { "kind" => "derived", "inputs" => connector, "signals" => signals })
    [ evaluation.outcome, evaluation.reason_code ].compact
  end

  def igj_roles(cuit, *roles)
    { "person.roles" => { "facts" => [ { "field" => "person.role", "value" => { "company_cuit" => cuit, "roles" => roles } } ] } }
  end
end

RSpec.configure do |config|
  config.include DerivationContextHelpers
end
