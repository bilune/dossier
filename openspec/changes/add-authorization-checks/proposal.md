Issue: #24

# Proposal

## Why

The applicant's authority to act for the company is not verified, nobody checks that the applicant
really controls the company, and the officers and beneficial owners are not screened. Auto-approve
requires `applicant_authorization`, `control_proof` and `watchlists`, so no case can be approved.

## What Changes

- Submissions accept the optional `applicant` (DNI and name) and customer-supplied evidence:
  `identity_verification` (result of the customer's own identity check of the applicant) and
  `bank_account` (titularity result of an account).
- `applicant_authorization` (derived): the applicant is a representative officer in force in the
  acta, corroborated by IGJ when the company is registered there, or an attorney under a poder in
  force with sufficient powers granted by a representative officer. `warn` on an expired mandate,
  an officer missing from IGJ, an expired poder, insufficient powers or an unverified grantor;
  `fail` without any authority; `unverified` without an applicant.
- `control_proof` (derived): independent signals are the officer match, the identity verification
  and the bank account titularity. `pass` with two, `warn` with one, `unverified` with none.
- `watchlists`: the company name and every person of the case (applicant, officers, holders,
  attorneys and derived beneficial owners) are screened against sanctions lists, PEP and adverse
  media. Any hit warns; a source that does not answer leaves it unverified.
- Planner subjects for the applicant's DNI, the company name and the case's people; a subject can
  name several identifiers, one task each.
- The three checks join `pol_ar_default`, so a clean case can be approved when the policy enables it.

## Capabilities

### New Capabilities

- `applicant-authorization`: authorization, control proof and screening of the case's people.

### Modified Capabilities

- `submission-intake`: applicant and customer-supplied evidence.
- `submission-run`: person subjects and checks without inputs to ask.

## Impact

`apps/web` (migration, planner, derivations, controller, serializer), `contracts/openapi/v1.yaml`,
`country_packs/ar` (checks, rules, policy, RFI messages).
