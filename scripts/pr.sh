#!/usr/bin/env bash
# Opens a pull request for the current branch once the local gate has passed.
# Usage: scripts/pr.sh "type(scope): title" path/to/body.md
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$0")/lib.sh"

title="${1:-}"
body="${2:-}"
[[ -n "$title" && -f "$body" ]] || die 'usage: make pr TITLE="type(scope): subject" BODY=tmp/pr-body.md'

require_feature_branch
require_clean_tree
require_up_to_date_with_main
require_ci_passed_on "$(git rev-parse HEAD)"
python3 scripts/pr_gate.py pr --title "$title" --body-file "$body"

branch="$(git branch --show-current)"
git push --quiet --set-upstream origin "$branch"
gh pr create --base main --head "$branch" --title "$title" --body-file "$body"
python3 scripts/sync_tasks.py --base origin/main
