-- Privileges of the API role. Rails dumps structure.sql with --no-privileges, so grants live here and
-- are applied after every schema load or migration (lib/tasks/grants.rake) and before the test suite.
-- Idempotent.
-- tenants and api_keys stay owner-only: authentication runs before the role switch.
REVOKE ALL ON tenants, api_keys FROM legajo_api;
GRANT SELECT, INSERT, UPDATE ON submissions, idempotency_keys TO legajo_api;
-- A run plans check runs and dispatches connector tasks inside the tenant scope (ADR 0020); the
-- owner-run collector completes them.
GRANT SELECT, INSERT ON check_runs, connector_tasks TO legajo_api;
-- Advancing a case in the request (the run evaluates checks whose documents are already extracted)
-- updates its check runs; documents are uploaded in the tenant scope and extracted by an owner job.
GRANT UPDATE ON check_runs TO legajo_api;
GRANT SELECT, INSERT ON documents TO legajo_api;
-- An RFI answer sets aside the DNIs it replaces; the extraction stays the owner's.
GRANT UPDATE (superseded_at, updated_at) ON documents TO legajo_api;
-- A run decided in the request records its decision there; decisions are append-only.
GRANT SELECT, INSERT ON decisions TO legajo_api;
-- Answering an RFI happens in the request; a run decided there can open one.
GRANT SELECT, INSERT, UPDATE ON rfis TO legajo_api;
-- Reviewer decisions are recorded in the request (console or API) and never changed.
GRANT SELECT, INSERT ON reviews TO legajo_api;
-- Snapshot records (connector, operation, fetch time, digest; never the content) back the facts a
-- console page cites.
GRANT SELECT ON source_snapshots TO legajo_api;
-- Facts are written by owner-run jobs only; the API reads public facts and its own tenant's.
GRANT SELECT ON facts TO legajo_api;
-- Resolution is written by owner-run jobs. Nodes are keys only; identifiers, relationships and
-- proposals are scoped like the facts they come from.
GRANT SELECT ON entities, persons, identifiers, relationships, resolution_proposals TO legajo_api;
-- Webhooks: requests register endpoints and write outbox events and replay deliveries; the owner-run
-- dispatcher sends them (ADR 0020).
GRANT SELECT, INSERT ON webhook_endpoints, outbox_events, webhook_deliveries TO legajo_api;
-- Solid Queue tables hold every tenant's jobs and have no policy: never reachable from the API role.
DO $$
DECLARE queue_table text;
BEGIN
  FOR queue_table IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename LIKE 'solid_queue_%' LOOP
    EXECUTE format('REVOKE ALL ON %I FROM legajo_api', queue_table);
  END LOOP;
END $$;
