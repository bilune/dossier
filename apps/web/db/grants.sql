-- Privileges of the API role. Rails dumps structure.sql with --no-privileges, so grants live here and
-- are applied after every schema load or migration (lib/tasks/grants.rake) and before the test suite.
-- Idempotent.
-- tenants and api_keys stay owner-only: authentication runs before the role switch.
REVOKE ALL ON tenants, api_keys FROM legajo_api;
GRANT SELECT, INSERT, UPDATE ON submissions, idempotency_keys TO legajo_api;
-- connector_tasks: the API will enqueue through it once submissions dispatch checks (#6); no access yet.
REVOKE ALL ON connector_tasks FROM legajo_api;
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
