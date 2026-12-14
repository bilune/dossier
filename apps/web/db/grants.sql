-- Privileges of the API role. Rails dumps structure.sql with --no-privileges, so grants live here and
-- are applied after every schema load or migration (lib/tasks/grants.rake) and before the test suite.
-- Idempotent.
-- tenants and api_keys stay owner-only: authentication runs before the role switch.
REVOKE ALL ON tenants, api_keys FROM legajo_api;
GRANT SELECT, INSERT, UPDATE ON submissions, idempotency_keys TO legajo_api;
-- connector_tasks: the API will enqueue through it once submissions dispatch checks (#6); no access yet.
REVOKE ALL ON connector_tasks FROM legajo_api;
