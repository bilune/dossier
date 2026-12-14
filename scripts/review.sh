#!/usr/bin/env bash
# Runs a Codex review of the current branch against main and posts it on the open PR.
# The log is kept under tmp/reviews/ (gitignored).
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$0")/lib.sh"

require_feature_branch
require_clean_tree
pr_json="$(gh pr view --json number,headRefOid)" || die "no open pull request for this branch; run make pr first"
number="$(jq -r .number <<<"$pr_json")"
head="$(jq -r .headRefOid <<<"$pr_json")"
[[ "$(git rev-parse HEAD)" == "$head" ]] || die "local HEAD differs from the PR head; push first"

# At most two rounds: the first covers the whole branch, the second only the commits made since.
reviewed="$(gh api --paginate "repos/{owner}/{repo}/pulls/${number}/reviews" \
  --jq '.[].body | capture("<!-- codex-review head=(?<sha>[0-9a-f]{40})").sha')"
rounds="$(grep -c . <<<"$reviewed" || true)"
(( rounds < 2 )) || die "this PR already had two Codex review rounds; answer the findings and run make merge"
range="origin/main...HEAD"
(( rounds == 0 )) || range="$(tail -n1 <<<"$reviewed")..HEAD"

mkdir -p tmp/reviews
log="tmp/reviews/pr-${number}-${head:0:12}.log"
git fetch --quiet origin main
echo "running Codex review round $((rounds + 1)) of PR #${number} at ${head:0:12} over $range (log: $log)"
# The effort override matters: the global default never finishes, and stdin must be closed.
# --base cannot be combined with custom instructions, so the instructions name the diff.
codex review -c model_reasoning_effort="high" \
  "$(sed "s|DIFF_RANGE|$range|" scripts/review_instructions.md)" < /dev/null > "$log" 2>&1 || die "codex review failed; see $log"
python3 scripts/post_review.py --pr "$number" --head "$head" --log "$log"
