# Design

## Rule language

`rules.yaml` lists, per connector check, rules evaluated in order; the first whose conditions hold
gives `[outcome, reason_code]`. Every list ends with an unconditional rule (checked at load).
Conditions:

- Connector: `input` (capability), `outcome` (one or a list), `field` with `is` (the field's single
  distinct value), `above` (any integer value, or `ext` country extension value, above a bound) or
  alone (the field has a value). A compared value that is not an integer gives `source_error`.
- Documents (one rule list for every `document_<type>` check, per upload, worst outcome wins):
  `document` (`missing`, `failed`, `rejected`), `warning` or `finding` (a code, a list or `any`); the
  reason `{matched}` names the matched code.

Before any rule, a connector input that did not answer leaves the check `unverified` with
`source_unavailable` (unavailable, rate limited) or `source_error` (ADR 0008); that is platform
behaviour, not pack content.

## Captured inputs

When a check settles, `CheckEvaluator` captures its inputs as JSON and stores them on the check run
(`evaluated_inputs`): per capability the task outcome (`invalid_result` for an untrusted result) and
the facts about the subject (id, field, value, country extension, source, confidence, observed time,
snapshot), or per document its id, SHA-256, status, intake warnings and finding codes. The rule pack
evaluates only that JSON, live and in replay.

## Decision

`RulePack#decide(checks:, auto_approve:, evaluated_at:)` is pure. `rejected` when a check failed
with a `reject_on` reason. Otherwise blockers are collected: `auto_approve_disabled`, every
`require_pass` check not passed (absent checks included), any document check not passed, no
authoritative `entity.status` fact (source `ar_arca_ci`, confidence at least 0.95, observed within
24 hours of the evaluation time), entity type outside SA, SRL and SAS. No blocker means `approved`,
any means `needs_review`. Freshness is measured from the recorded evaluation time, never the replay
time (ADR 0007).

The M5 checks are in `require_pass`, so no case auto-approves until they exist, even with a policy
that enables it.

## Records and replay

`decisions` (append-only, tenant-scoped): submission, outcome, rule pack version, policy id, version
and auto-approve flag, pack version, evaluation time, `checks` (code to outcome, reason and inputs),
`inputs_sha256` over the canonical JSON of `checks`, blockers and RFI items. `Decision#replay`
re-evaluates every check from its recorded inputs and decides again with the recorded policy flag and
evaluation time; it refuses a record from another pack version, with altered inputs or with a check
recorded without inputs.

Evaluation and decision use the pack version and policy the run pinned; only the deployed version is
on disk, so a case pinned to another refuses instead of mixing rules. A decision whose checks settled
to the same inputs as the previous one is not recorded again.

## RFI items

For each check that did not pass, sorted by code, the reason code's entry in `rfi/es-AR.yml` gives
`{code, check, document_type, message}`; reasons without an entry give no item. Items are recorded on
every non-rejected decision; #34 decides when they open an RFI.
