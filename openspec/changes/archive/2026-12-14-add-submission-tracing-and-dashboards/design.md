# Design

## One trace per submission

`SubmissionRun.start!` stores the carrier of its `verification.run` span in
`submissions.trace_context`. Work done later for the case runs in a span of that trace through
`Dossier::Tracing.in_span_from`, which links the span that was current (a job's or a request's), so
the case's trace and the job's or request's own trace lead to each other:

- `document.extract` wraps the pipeline call and what its answer starts;
- `connector_task.collect` already continued the task's carrier;
- `verification.recheck`, `verification.rfi_answer` and `case.review`.

`DocpipeClient` sends the current context as `traceparent`. The pipeline uses FastAPI's native
telemetry, which joins the caller's trace; its logs stay off because they carry exception messages.
LLM calls go through `TracedProvider`, whose span names the task, prompt version and model only.

## Metrics

The worker reports `dossier.connector.tasks` (counter by connector, capability, outcome, cached) and
`dossier.connector.duration` (histogram), the RED signals per connector. `HealthGauges` reads breaker
state and pending tasks from the database when the metric reader collects, on its own connection,
so every worker reports the shared state. The pipeline's request duration comes from FastAPI.
Tempo's span metrics give rates and latencies of the web app's spans without a Ruby metrics SDK.

## Dashboards

`infra/grafana/dashboards.yaml` is mounted into the LGTM container's provisioning folder and points
at `infra/grafana/dashboards/`: Sources (rate, error ratio, p95 and outcomes per connector, breaker
timeline, queue depth, cache hit ratio) and Submissions (runs, re-checks, reviews, LLM calls, case
step rates and latencies, pipeline latency, recent submission traces).

## Redaction

The web app instruments everything (`use_all`), so specs record what production would export.
Spans leave the process only through `Dossier::RedactingSpanExporter`, which masks identifiers with
`Dossier::Redactor` and replaces query strings, which can carry names, with `****`. Python spans carry
no identifiers by construction. The collector masks identifiers again.
