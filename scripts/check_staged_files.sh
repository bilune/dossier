#!/usr/bin/env bash
# pre-commit hook: refuse environment files and large blobs outside fixtures/.
set -euo pipefail

max_bytes=$((5 * 1024 * 1024))
status=0
for path in "$@"; do
  case "$path" in
    .env.example) ;;
    .env | .env.* | */.env | */.env.*)
      echo "error: $path looks like an environment file; it must not be committed" >&2
      status=1
      ;;
  esac
  if [[ -f "$path" && "$path" != fixtures/* ]] && (($(wc -c < "$path") > max_bytes)); then
    echo "error: $path is larger than 5 MB; only fixtures/ may hold large files" >&2
    status=1
  fi
done
exit "$status"
