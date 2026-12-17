Issue: #22

# Proposal

## Why

Check outcomes come from hand-written Ruby per check and the case decision is a hardcoded rule, so
decisions are neither versioned nor replayable, and auto-approve does not exist.

## What Changes

- Rule pack `ar/rules@0.1` in `country_packs/ar/rules.yaml`: ordered declarative rules per connector
  check and for document checks, auto-reject reason codes, and the auto-approve conditions of
  argentina.md §2.8. A Ruby interpreter (`Dossier::RulePack`) evaluates them; the per-check Ruby
  evaluators go away.
- A check stores the inputs it was evaluated on (task outcomes and facts, or document statuses,
  warnings and findings).
- Case decider: `rejected` on a hard fact, `approved` only when the policy enables auto-approve and
  every §2.8 condition holds, else `needs_review`. Auto-approve stays off in `pol_ar_default`.
- Decision recorder: an append-only `decisions` row per decision with the rule pack, policy,
  evaluation time, every check's inputs and outcome, their SHA-256, blockers and RFI items. Replaying
  a decision from its record gives the same outcome.
- RFI generator: one machine code and Spanish message per gap, from `country_packs/ar/rfi/es-AR.yml`.
  Items are recorded on the decision; opening an RFI is #34.

Out of scope: the `pending_rfi` loop (#34), the M5 checks that auto-approve requires
(`applicant_authorization`, `control_proof`, `ownership`, `watchlists`), the LLM reviewer summary.

## Capabilities

### New Capabilities

- `decision-engine`: rule pack evaluation, case decision, decision records and replay, RFI items.

### Modified Capabilities

- `submission-run`: checks and the case decision come from the rule pack.

## Impact

`country_packs/ar` (rules, RFI messages), `apps/web` (rule pack interpreter, migration, decision
model, decider), `docs/adr` (none expected).
