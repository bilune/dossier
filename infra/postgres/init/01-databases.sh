#!/bin/bash
# Runs once, on an empty data directory: databases, then roles (02-roles.sql). Extensions belong to
# migrations, so the committed dump matches a database built from migrations alone.
set -euo pipefail
for db in dossier_development dossier_test; do
  psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres -c "CREATE DATABASE $db"
done
