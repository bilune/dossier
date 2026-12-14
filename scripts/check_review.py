"""Verify a pull request's Codex review is complete and every finding is answered.

Usage: check_review.py --pr N --head SHA

Complete means a review of the head commit, or, once the two-round cap is reached, a last review
of an ancestor of the head (later commits only answer its findings; see AGENTS.md).

Answered means: each inline Codex finding has at least one reply, and each review that
lists findings outside the diff has a PR comment containing <!-- codex-response head=SHA -->
for the reviewed commit.
"""

import argparse
import json
import re
import subprocess
import sys

MAX_ROUNDS = 2

REVIEW_MARKER = re.compile(r"<!-- codex-review head=([0-9a-f]{40}) general=(\d+) -->")
FINDING_MARKER = "<!-- codex-finding -->"


def gh_list(path: str) -> list[dict[str, object]]:
    out = subprocess.run(["gh", "api", "--paginate", "--slurp", path], capture_output=True, text=True, check=True)
    return [item for page in json.loads(out.stdout) for item in page]


def capped_review_covers(reviewed_in_order: list[str], head: str) -> bool:
    if len(reviewed_in_order) < MAX_ROUNDS:
        return False
    last = reviewed_in_order[-1]
    ancestor = subprocess.run(["git", "merge-base", "--is-ancestor", last, head]).returncode == 0
    if ancestor:
        print(f"note: review cap reached; commits after {last[:12]} answer its findings")
    return ancestor


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    repo = "{owner}/{repo}"
    reviews = gh_list(f"repos/{repo}/pulls/{args.pr}/reviews")
    comments = gh_list(f"repos/{repo}/pulls/{args.pr}/comments")
    discussion = gh_list(f"repos/{repo}/issues/{args.pr}/comments")

    errors = []
    reviewed = {m.group(1): int(m.group(2)) for r in reviews if (m := REVIEW_MARKER.search(str(r.get("body", ""))))}
    if args.head not in reviewed and not capped_review_covers(list(reviewed), args.head):
        errors.append(f"no Codex review for head {args.head[:12]}; run make review")
    replied_to = {c.get("in_reply_to_id") for c in comments}
    unanswered = [c for c in comments if FINDING_MARKER in str(c.get("body", "")) and c["id"] not in replied_to]
    errors += [f"unanswered Codex finding: {c['html_url']}" for c in unanswered]
    responses = "\n".join(str(c.get("body", "")) for c in discussion)
    for sha, general in reviewed.items():
        if general and f"<!-- codex-response head={sha} -->" not in responses:
            errors.append(f"review of {sha[:12]} lists {general} findings outside the diff without a response comment")
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
