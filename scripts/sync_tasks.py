"""Render an OpenSpec change's tasks.md into a managed block of its linked issue.

tasks.md in the repository is the source of truth; the issue only mirrors it.
The issue comes from an "Issue: #n" line in the change's proposal.md. Only the
text between the markers is rewritten; the rest of the issue body is kept.

Usage: sync_tasks.py [--dry-run] (--base REF | CHANGE_DIR...)
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from pr_gate import change_dirs, changed_files  # noqa: E402

START, END = "<!-- tasks:start -->", "<!-- tasks:end -->"
BLOCK = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)
ISSUE_LINE = re.compile(r"^Issue:\s*(?:#|\S*/issues/)(\d+)", re.MULTILINE)
TASK = re.compile(r"^\s*- \[([ xX])\]")
KEPT_LINE = re.compile(r"^(#{2,4} |\s*- \[[ xX]\])")


def gh(*args: str, stdin: str | None = None) -> str:
    return subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, check=True).stdout


def linked_issue(change: Path) -> int | None:
    proposal = change / "proposal.md"
    match = ISSUE_LINE.search(proposal.read_text()) if proposal.exists() else None
    return int(match.group(1)) if match else None


def render_block(change: Path, repo: str, commit: str) -> str:
    lines = (change / "tasks.md").read_text().splitlines()
    tasks = [m.group(1) for m in map(TASK.match, lines) if m]
    done = sum(1 for mark in tasks if mark.lower() == "x")
    state = "archived, " if change.parent.name == "archive" else ""
    source = change.joinpath("tasks.md").as_posix()
    checklist = "\n".join(line.replace("## ", "#### ", 1) for line in lines if KEPT_LINE.match(line))
    return (
        f"{START}\n### Tasks ({state}{done} of {len(tasks)} done)\n\n"
        f"Mirrored from [`{source}`](https://github.com/{repo}/blob/{commit}/{source}); edit it there.\n\n"
        f"{checklist}\n{END}"
    )


def updated_body(body: str, block: str) -> str:
    if BLOCK.search(body):
        return BLOCK.sub(lambda _: block, body, count=1)
    return f"{body.rstrip()}\n\n{block}\n" if body.strip() else f"{block}\n"


def sync(change: Path, repo: str, commit: str, dry_run: bool) -> None:
    issue = linked_issue(change)
    if issue is None:
        print(f"{change}: no 'Issue: #n' line in proposal.md, nothing to sync")
        return
    block = render_block(change, repo, commit)
    body = json.loads(gh("issue", "view", str(issue), "--json", "body"))["body"]
    new_body = updated_body(body, block)
    if new_body == body:
        print(f"{change}: issue #{issue} already up to date")
    elif dry_run:
        print(f"{change}: would update issue #{issue}:\n{block}")
    else:
        gh("issue", "edit", str(issue), "--body-file", "-", stdin=new_body)
        print(f"{change}: updated issue #{issue}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--base")
    parser.add_argument("changes", nargs="*", type=Path)
    args = parser.parse_args()
    if args.base:
        active, archived = change_dirs(changed_files(args.base))
        changes = sorted(active | archived)
    else:
        changes = args.changes
    if not changes:
        print("no OpenSpec changes to sync")
        return 0
    repo = json.loads(gh("repo", "view", "--json", "nameWithOwner"))["nameWithOwner"]
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    for change in changes:
        sync(change, repo, commit, args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
