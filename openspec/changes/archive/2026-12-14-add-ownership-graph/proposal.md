Issue: #23

# Proposal

## Why

Beneficial owners are not derived from the documents or reconciled with what the applicant
declares, so the `ownership` check that auto-approve requires never runs.

## What Changes

- Submissions accept an optional declaration of beneficial owners (`declared_beneficial_owners`:
  name and DNI each; an empty list declares none above the threshold).
- Derived checks: a pack check can name the document types it reads and a derivation that turns
  them (and any connector inputs) into signals. It waits in `pending` until those documents settle,
  then runs; its rules match on signals. An RFI answer bringing one of those types runs it again.
- The `ownership` check derives the ownership graph from the share register: direct holders, and
  corporate holders resolved through the owner relationships known for them (#35), multiplying
  along paths and summing across them, with cycle detection. Natural persons at or above the
  policy threshold (10% in `pol_ar_default`) are the beneficial owners; with none, the officers in
  force are the senior managing officials.
- Outcomes: `warn` when the register is missing, a foreign company is in the chain (the chain stops
  there), a corporate holder's owners are unknown, the declaration is missing or differs from the
  derived owners; `fail` when no natural person is identified; `pass` otherwise.
- RFI items can name the document type they request, so an ownership gap asks for the register.

## Capabilities

### New Capabilities

- `ownership`: beneficial owner derivation and reconciliation.

### Modified Capabilities

- `submission-run`: derived checks wait for their documents and re-run on RFI answers.
- `submission-intake`: the beneficial owner declaration.
- `decision-engine`: rules over signals; RFI items with a document type.

## Impact

`apps/web` (migration, planner, evaluator, run, derivation, rule pack, serializers),
`contracts/openapi/v1.yaml`, `country_packs/ar` (checks, rules, policy, RFI messages).
