#!/bin/bash
# Runs once, on an empty data directory: databases, extensions, then roles (02-roles.sql).
set -euo pipefail
for db in legajo_development legajo_test; do
  psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres -c "CREATE DATABASE $db"
  psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$db" \
    -c "CREATE EXTENSION IF NOT EXISTS pg_trgm" -c "CREATE EXTENSION IF NOT EXISTS unaccent"
done
