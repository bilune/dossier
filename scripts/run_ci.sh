#!/usr/bin/env bash
# Runs the full gate on a clean tree and records the commit it passed on.
# make pr and make merge refuse to proceed without a stamp for the current HEAD.
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$0")/lib.sh"

require_clean_tree
sha="$(git rev-parse HEAD)"
rm -f "$(ci_stamp_file)"
make --no-print-directory ci-gate
[[ "$(git rev-parse HEAD)" == "$sha" ]] || die "HEAD moved while the gate ran"
require_clean_tree
echo "$sha" > "$(ci_stamp_file)"
echo "make ci passed on ${sha:0:12}"
