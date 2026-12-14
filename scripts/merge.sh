#!/usr/bin/env bash
# Merges the current branch's pull request with a rebase, after re-checking every gate:
# make ci on the PR head, the PR gate in merge mode, and a Codex review of that head with
# every finding answered.
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$0")/lib.sh"

require_feature_branch
require_clean_tree
require_up_to_date_with_main
pr_json="$(gh pr view --json number,headRefOid,title,body,state)" || die "no pull request for this branch"
number="$(jq -r .number <<<"$pr_json")"
head="$(jq -r .headRefOid <<<"$pr_json")"
[[ "$(jq -r .state <<<"$pr_json")" == "OPEN" ]] || die "PR #$number is not open"
[[ "$(git rev-parse HEAD)" == "$head" ]] || die "local HEAD differs from the PR head; push first"
require_ci_passed_on "$head"

body_file="$(mktemp)"
trap 'rm -f "$body_file"' EXIT
jq -r .body <<<"$pr_json" > "$body_file"
python3 scripts/pr_gate.py merge --title "$(jq -r .title <<<"$pr_json")" --body-file "$body_file"
python3 scripts/check_review.py --pr "$number" --head "$head"
python3 scripts/sync_tasks.py --base origin/main

gh pr merge "$number" --rebase --delete-branch
git switch --quiet main
git pull --quiet --ff-only origin main
echo "merged PR #$number"
