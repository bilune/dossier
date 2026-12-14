-- Privileges of the API role. Rails dumps structure.sql with --no-privileges, so grants live here and
-- are applied after every schema load or migration (lib/tasks/grants.rake) and before the test suite.
-- Idempotent.
GRANT SELECT ON tenants, api_keys TO legajo_api;
GRANT SELECT, INSERT, UPDATE ON submissions TO legajo_api;
