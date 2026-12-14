# Design

## Model

- `check_runs`: one row per check of a submission (`check_code`, `state` pending, running or
  completed, `outcome` pass, fail, warn or unverified, `reason_code`, `evidence_refs`, `attempt`,
  `next_run_at`). `attempt` and `next_run_at` are there for re-checks (#21); RFI re-planning (#34)
  creates new attempts of the affected check runs.
- `connector_tasks.check_run_id` links a task to the check it feeds; the idempotency key is a hash
  of submission, check code, capability, inputs and attempt (c4.md §4.1).
- `facts`: append-only, `subject` as `<scheme>:<value>`, `scope` `public` or `tenant` with
  `tenant_id` set only for tenant facts, `source` (connector name), `snapshot_sha256`,
  `observed_at` (the snapshot's fetch time), `recorded_at`. Row-level security lets the API role read
  public facts and its own tenant's; only owner-run jobs write.

## Collection

Facts are written by the Rails collector, not the worker, so the facts, the check outcome, the
status change and its outbox event commit in one transaction and Rails stays the single writer of
case state. The worker stays a stateless executor that writes its classified result.

## Decisions for the first check

`business_existence` passes on an active CUIT, fails on `not_found` or an inactive CUIT (hard facts
from the authoritative source), and is `unverified` otherwise (`source_unavailable` for
`unavailable` or `rate_limited`, `status_unknown`, `source_error` for anything else, including a
result that breaks its contract). A run with a failed check ends `rejected`; any other run ends
`needs_review`, because auto-approve is off by default.
