# Roadmap

Milestones follow the build order in [architecture/c4.md](architecture/c4.md), scoped for the
prototype. Each deliverable is an issue in the GitHub Project "dossier"
(<https://github.com/users/bilune/projects/2>, field Phase) and becomes one OpenSpec change when work
starts. The issues hold the detail; this page only names the milestones.

| Milestone | Goal |
|---|---|
| M1 Walking skeleton | Tenant and API key, `POST /v1/submissions` with CUIT validation (422 on a bad check digit), `POST /v1/submissions/{id}/run`, capability `entity.tax_status` through the ARCA constancia connector against the simulator, one fact written, one check evaluated, status change with a signed webhook, one trace end to end |
| M2 Connector SDK v1 and Argentine sources | Resilience guard (breaker, token bucket, bulkhead, retries, deadline), freshness cache, snapshots to the evidence store, padrón A13, apócrifos mirror, RNS and IGJ bulk mirrors with staging swaps, BCRA Central de Deudores, UN/OFAC lists, RePET, a fake PEP vendor |
| M3 Document pipeline and evals | Intake and instant validation, classifier, extractors for constancia, DNI, estatuto and acta, grounding verifier with Argentine validators, eval set from the synthetic data, eval gate on every extraction change |
| M4 Orchestrator and decision engine | Check planner, explicit state machine, timers and re-checks, invariant checker, transactional outbox, rule pack `ar/rules@0.1`, RFI generator, the outage-and-recovery scenario passing |
| M5 Ownership, screening, query API | Ownership graph at 10% with derived versus declared reconciliation, screening matcher, `applicant_authorization` and `control_proof` v1, query endpoints with row-level security tests |
| M6 Review console and report | Hotwire review console with click-to-source, printable HTML report, demo script |
