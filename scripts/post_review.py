"""Post a Codex review log to a pull request: one review with a summary and inline comments.

Usage: post_review.py --pr N --head SHA --log FILE [--dry-run]

A log whose final response cannot be read is an error: posting nothing is safer than posting
"no findings".

The summary carries a marker with the head commit; make merge requires one for the commit it
merges, a reply on every inline finding, and a response comment when the review lists findings
that are not tied to a line.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).parent
REPO_ROOT = SCRIPTS.parent.resolve()
MODEL = re.compile(r"^model:\s*(\S+)", re.MULTILINE)
EFFORT = re.compile(r"^reasoning effort:\s*(\S+)", re.MULTILINE)
FINDING_MARKER = "<!-- codex-finding -->"
NO_FINDINGS = "No findings."
PROSE_FINDING = re.compile(r"^- \[(P[0-3])\] (.+?) — (/.+?):(\d+)(?:-(\d+))?$", re.MULTILINE)
PROSE_BULLET = re.compile(r"^- \[P[0-3]\] ", re.MULTILINE)
FIELD = re.compile(r'^\s*"(title|body|absolute_file_path|start|end|overall_explanation)": ("(?:.*)"|\d+),?$')


class UnparseableReview(ValueError):
    pass


def review_marker(head: str, general: int) -> str:
    return f"<!-- codex-review head={head} general={general} -->"


def final_response(log: str) -> str:
    """Return Codex's final message: everything after the last line that reads exactly 'codex'."""
    marks = list(re.finditer(r"^codex$", log, re.MULTILINE))
    if not marks:
        raise UnparseableReview("the log has no final Codex response")
    return undouble(log[marks[-1].end() :].strip())


def undouble(response: str) -> str:
    """Codex writes the final message to both stdout and stderr, so the log can hold it twice."""
    first_line = response.split("\n", 1)[0]
    repeat = response.find(f"\n{first_line}\n", len(first_line))
    if repeat > 0 and response[:repeat].strip() == response[repeat:].strip():
        return response[:repeat].strip()
    return response


def parse(log: str) -> tuple[str, list[dict[str, Any]]]:
    """Return the overall explanation and findings of the final review response.

    Codex answers either with a JSON object ({"findings": [...], "overall_explanation": ...}) or
    with prose bullets ("- [P2] Title — /abs/path:12-14" followed by an indented body).
    """
    response = final_response(log)
    explanation, findings = parse_json(response) if response.startswith("{") else parse_prose(response)
    for finding in findings:
        if not finding.get("title") or not finding.get("body"):
            raise UnparseableReview(f"a finding has no title or body: {finding}")
    return explanation, findings


def parse_json(response: str) -> tuple[str, list[dict[str, Any]]]:
    try:
        data = json.loads(response)
    except json.JSONDecodeError:
        data = parse_lines(response)
    if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
        raise UnparseableReview("the JSON response has no findings list")
    return str(data.get("overall_explanation", "")), data["findings"]


def parse_lines(response: str) -> dict[str, Any]:
    """Read a pretty-printed review object whose strict parse failed.

    The model sometimes leaves a quote unescaped inside a string. Codex prints one field per line,
    so each string value runs from the first quote after the key to the last quote on the line. The
    object must be complete: an opening findings list and a closing brace.
    """
    lines = response.splitlines()
    if '  "findings": [' not in lines or lines[-1] != "}":
        raise UnparseableReview("the JSON response is truncated or malformed")
    findings: list[dict[str, Any]] = []
    result: dict[str, Any] = {"findings": findings}
    for line in lines:
        match = FIELD.match(line)
        if not match:
            continue
        key, raw = match.groups()
        value = unescape(raw) if raw.startswith('"') else int(raw)
        if key == "title":
            findings.append({"title": value, "code_location": {"line_range": {}}})
        elif key == "overall_explanation":
            result[key] = value
        elif findings and key == "body":
            findings[-1]["body"] = value
        elif findings and key == "absolute_file_path":
            findings[-1]["code_location"]["absolute_file_path"] = value
        elif findings and key in ("start", "end"):
            findings[-1]["code_location"]["line_range"][key] = value
    if len(findings) != response.count('"title":'):
        raise UnparseableReview("some findings in the JSON response could not be read")
    return result


def parse_prose(response: str) -> tuple[str, list[dict[str, Any]]]:
    bullets = list(PROSE_FINDING.finditer(response))
    if len(bullets) != len(PROSE_BULLET.findall(response)):
        raise UnparseableReview("a finding bullet does not have the '— /path:line' form")
    if not bullets and response.splitlines()[-1] == NO_FINDINGS:
        return response, []
    if not bullets:
        raise UnparseableReview(f"the prose response lists no findings and does not end with '{NO_FINDINGS}'")
    findings = []
    for bullet, following in zip(bullets, [*bullets[1:], None]):
        body_end = following.start() if following else len(response)
        body = " ".join(line.strip() for line in response[bullet.end() : body_end].splitlines() if line.strip())
        priority, title, path, start, end = bullet.groups()
        location = {"absolute_file_path": path, "line_range": {"start": int(start), "end": int(end or start)}}
        findings.append({"title": f"[{priority}] {title}", "body": body, "code_location": location})
    return response[: bullets[0].start()].strip(), findings


def unescape(quoted: str) -> str:
    inner = quoted[1:-1]
    try:
        return str(json.loads(f'"{inner}"'))
    except json.JSONDecodeError:
        return str(json.loads('"' + re.sub(r'(?<!\\)"', r'\\"', inner) + '"'))


def location(finding: dict[str, Any]) -> tuple[str, int] | None:
    loc = finding.get("code_location") or {}
    path, lines = loc.get("absolute_file_path"), loc.get("line_range") or {}
    if not path or not isinstance(lines.get("end"), int):
        return None
    try:
        relative = Path(path).resolve().relative_to(REPO_ROOT)
    except ValueError:
        return None
    return relative.as_posix(), lines["end"]


def finding_text(finding: dict[str, Any]) -> str:
    return f"**{finding.get('title', '')}**\n\n{finding.get('body', '')}"


def first_group(pattern: re.Pattern[str], text: str, default: str) -> str:
    match = pattern.search(text)
    return match.group(1) if match else default


def summary_body(header: str, explanation: str, general: list[dict[str, Any]], head: str) -> str:
    parts = [header, explanation]
    if general:
        parts.append("Findings not tied to a diff line:")
        parts += [f"- {finding_text(f)}".replace("\n\n", " ") for f in general]
    parts.append(review_marker(head, len(general)))
    return "\n\n".join(p for p in parts if p)


def require_allowed_terms(text: str) -> None:
    checker = SCRIPTS / "check_forbidden_terms.py"
    if subprocess.run([sys.executable, str(checker), "--stdin", "review"], input=text, text=True).returncode:
        sys.exit("review text contains a forbidden term; nothing was posted")


def post(path: str, payload: dict[str, Any]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["gh", "api", "--method", "POST", path, "--input", "-"],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--head", required=True)
    parser.add_argument("--log", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    log = args.log.read_text()
    try:
        explanation, findings = parse(log)
    except UnparseableReview as error:
        sys.exit(f"error: {error}; see {args.log}")
    header = (
        f"**Codex review ({first_group(MODEL, log, 'unknown model')}, "
        f"effort {first_group(EFFORT, log, 'unknown')})** of `{args.head[:12]}`: {len(findings)} findings"
    )
    located = [(f, location(f)) for f in findings]
    comments = [
        {"path": loc[0], "line": loc[1], "side": "RIGHT", "body": f"{finding_text(f)}\n\n{FINDING_MARKER}"}
        for f, loc in located
        if loc
    ]
    general = [f for f, loc in located if not loc]
    body = summary_body(header, explanation, general, args.head)
    require_allowed_terms(body + "".join(c["body"] for c in comments))
    if args.dry_run:
        print(body)
        print(json.dumps(comments, indent=2))
        return 0

    path = f"repos/{{owner}}/{{repo}}/pulls/{args.pr}/reviews"
    result = post(path, {"commit_id": args.head, "event": "COMMENT", "body": body, "comments": comments})
    if result.returncode and comments:
        # GitHub rejects the whole review when any comment points outside the diff.
        fallback = summary_body(header, explanation, findings, args.head)
        result = post(path, {"commit_id": args.head, "event": "COMMENT", "body": fallback})
        comments = []
    if result.returncode:
        sys.exit(result.stderr or result.stdout)
    print(f"posted Codex review on PR #{args.pr}: {len(findings)} findings ({len(comments)} inline)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
