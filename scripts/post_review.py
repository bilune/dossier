"""Post a Codex review log to a pull request: one review with a summary and inline comments.

Usage: post_review.py --pr N --head SHA --log FILE [--dry-run]

The summary carries a marker with the head commit; make merge requires one for the
commit it merges, a reply on every inline finding, and a response comment when the
review lists findings that are not tied to a line.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).parent
FINDINGS = re.compile(r"^BEGIN_FINDINGS_JSON\s*$(.*?)^END_FINDINGS_JSON\s*$", re.MULTILINE | re.DOTALL)
MODEL = re.compile(r"^model:\s*(\S+)", re.MULTILINE)
EFFORT = re.compile(r"^reasoning effort:\s*(\S+)", re.MULTILINE)
FINDING_MARKER = "<!-- codex-finding -->"


def review_marker(head: str, general: int) -> str:
    return f"<!-- codex-review head={head} general={general} -->"


def gh_api(path: str, payload: dict[str, object]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["gh", "api", "--method", "POST", path, "--input", "-"],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
    )


def parse(log: str) -> tuple[str, list[dict[str, object]]]:
    blocks = FINDINGS.findall(log)
    if not blocks:
        tail = "\n".join(log.strip().splitlines()[-60:])
        return f"Codex did not return structured findings. Raw output tail:\n\n```\n{tail}\n```", []
    data = json.loads(blocks[-1])
    return str(data.get("summary", "")), list(data.get("findings", []))


def first_group(pattern: re.Pattern[str], text: str, default: str) -> str:
    match = pattern.search(text)
    return match.group(1) if match else default


def finding_text(finding: dict[str, object]) -> str:
    return f"**[{finding.get('severity', 'P3')}] {finding.get('title', '')}**\n\n{finding.get('body', '')}"


def require_allowed_terms(text: str) -> None:
    checker = SCRIPTS / "check_forbidden_terms.py"
    if subprocess.run([sys.executable, str(checker), "--stdin", "review"], input=text, text=True).returncode:
        sys.exit("review text contains a forbidden term; edit the log and post again")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--head", required=True)
    parser.add_argument("--log", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    log = args.log.read_text()
    summary, findings = parse(log)
    model = first_group(MODEL, log, "unknown model")
    effort = first_group(EFFORT, log, "unknown")
    inline = [f for f in findings if f.get("path") and isinstance(f.get("line"), int)]
    general = [f for f in findings if f not in inline]

    def body(general_findings: list[dict[str, object]]) -> str:
        parts = [f"**Codex review ({model}, effort {effort})** of `{args.head[:12]}`", summary]
        if general_findings:
            parts.append("Findings not tied to a diff line:")
            parts += [f"- {finding_text(f)}".replace("\n\n", " ") for f in general_findings]
        if not findings:
            parts.append("No findings.")
        parts.append(review_marker(args.head, len(general_findings)))
        return "\n\n".join(p for p in parts if p)

    comments = [
        {"path": f["path"], "line": f["line"], "side": "RIGHT", "body": f"{finding_text(f)}\n\n{FINDING_MARKER}"}
        for f in inline
    ]
    require_allowed_terms(body(general) + "".join(c["body"] for c in comments))
    if args.dry_run:
        print(body(general))
        print(json.dumps(comments, indent=2))
        return 0

    repo = json.loads(subprocess.run(["gh", "repo", "view", "--json", "nameWithOwner"], capture_output=True, text=True, check=True).stdout)["nameWithOwner"]
    path = f"repos/{repo}/pulls/{args.pr}/reviews"
    payload = {"commit_id": args.head, "event": "COMMENT", "body": body(general), "comments": comments}
    result = gh_api(path, payload)
    if result.returncode and comments:
        # GitHub rejects the whole review when any comment points outside the diff.
        result = gh_api(path, {"commit_id": args.head, "event": "COMMENT", "body": body(findings)})
    if result.returncode:
        sys.exit(result.stderr or result.stdout)
    print(f"posted Codex review on PR #{args.pr}: {len(findings)} findings ({len(comments)} inline)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
