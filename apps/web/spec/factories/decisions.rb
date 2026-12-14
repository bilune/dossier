FactoryBot.define do
  factory :decision do
    submission
    tenant_id { submission.tenant_id }
    outcome { "needs_review" }
    rule_pack { "ar/rules@0.3" }
    pack_version { "0.3.0" }
    policy_id { "pol_ar_default" }
    policy_version { 3 }
    auto_approve { false }
    evaluated_at { Time.current }
    checks { {} }
    inputs_sha256 { Decision.inputs_sha256(checks) }
  end
end
