-- Cluster-wide roles. pg_dump leaves them out of structure.sql, so this file runs before any schema
-- load: automatically on a fresh container, and through `make db-roles` on an existing cluster.
-- Idempotent.
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'dossier_api') THEN
    CREATE ROLE dossier_api NOLOGIN;
  END IF;
END
$$;

GRANT dossier_api TO CURRENT_USER;
