Issue: #37

# Proposal

## Why

Nothing shows the system working end to end in one command: seeing a case go through the sources,
the document pipeline, the rules, a reviewer and an RFI takes several services and many requests.

## What Changes

- `make demo` starts the simulator, document pipeline, connector worker, jobs and web app on a fresh
  `dossier_demo` database, runs four narrated cases through the public API and stops everything.
- Each case prints its statuses, check outcomes and result; the run ends with the review console,
  each case's report file and its Grafana trace.
- A submission may name a policy of its country's pack at intake (`policy_id`); the run pins it, or
  the default. The Argentine pack gains `pol_ar_auto_approve`, the default policy with auto-approve on.

## Capabilities

### New Capabilities

- `demo`: the end-to-end demo run.

### Modified Capabilities

- `submission-intake`: a submission may request a policy.

## Impact

`python/src/dossier/demo`, `Makefile`, `apps/web` (intake, run, serializer, `demo:api_key` task),
`contracts/openapi/v1.yaml`, `country_packs/ar/policies`, README.
