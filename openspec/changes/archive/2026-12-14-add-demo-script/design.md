# Design

## Its own database

The demo drops and loads `dossier_demo` on every run, so it never touches development data and every
run starts from the same state; the ARCA development certificate, mirrors and a new API key are
created each time. Every process gets the database through `DATABASE_URL` and `DOSSIER_DATABASE_URL`.

## Processes

Each service runs in its own process group with its log in `tmp/demo/`; the run waits for the
simulator, pipeline and web app to answer, and stops every group on the way out, after an error or
Ctrl-C too. Re-checks are a few seconds apart (`DOSSIER_RECHECK_BASE_SECONDS`), and the processes
export telemetry to the local collector.

## Cases

The cases come from the synthetic manifest (`pampa_sur_complete`, `arca_outage_recovers`): the
company, the applicant from their DNI label, the owners from the share register label, the documents
and the failure to inject.

1. Outage: the scenario's injection makes the constancia service fail as many times as the guard
   retries, so the check turns unverified and the timer's re-check reaches the recovered service.
   It runs first because ARCA answers are reused for 24 hours: after any other case the lookup would
   come from cache and never reach the failing service.
2. Happy path under `pol_ar_auto_approve`.
3. Human review under the default policy, approved through `PUT /v1/submissions/{id}/status`.
4. RFI: the acta is left out, the rules request it, the demo uploads it and answers the RFI.

## Choosing a policy

`policy_id` at intake is validated against the deployed pack and stored in the column the run pins,
so the run uses it instead of the default. The response shows the requested policy, then the pinned
one.
