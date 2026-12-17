# shellcheck shell=bash
# Shared helpers for the workflow scripts. Source it; do not execute it.

die() {
  echo "error: $*" >&2
  exit 1
}

ci_stamp_file() {
  git rev-parse --git-path dossier-ci-passed
}

require_clean_tree() {
  [[ -z "$(git status --porcelain)" ]] || die "working tree is not clean; commit or stash first"
}

require_feature_branch() {
  local branch
  branch="$(git branch --show-current)"
  [[ -n "$branch" && "$branch" != "main" ]] || die "run this from a feature branch, not main"
}

require_up_to_date_with_main() {
  git fetch --quiet origin main
  git merge-base --is-ancestor origin/main HEAD || die "branch is behind origin/main; rebase onto it first"
}

require_ci_passed_on() {
  local sha="$1" stamp
  stamp="$(ci_stamp_file)"
  [[ -f "$stamp" && "$(cat "$stamp")" == "$sha" ]] || die "make ci has not passed on ${sha:0:12}; run make ci"
}
