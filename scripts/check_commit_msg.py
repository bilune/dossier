"""Validate a commit message: Conventional Commits header, body layout, allowed terms.

Usage: check_commit_msg.py MESSAGE_FILE
       check_commit_msg.py --header "feat(web): add x"   (PR titles)
"""

import re
import subprocess
import sys
from pathlib import Path

TYPES = ("feat", "fix", "perf", "refactor", "test", "docs", "build", "ci", "chore", "revert")
SCOPES = (
    "web", "orchestrator", "decisions", "query", "sdk", "connectors", "docpipe", "llm",
    "sim", "synth", "evals", "contracts", "packs", "infra", "tooling", "deps", "docs",
    "adr", "spec", "repo",
)  # fmt: skip
HEADER = re.compile(rf"^(?P<type>{'|'.join(TYPES)})(\((?P<scope>[a-z0-9-]+)\))?!?: (?P<subject>.+)$")
MAX_HEADER = 72
MAX_BODY_LINE = 100
PAST_TENSE = re.compile(r"^[a-z]+ed\b")


def header_errors(header: str) -> list[str]:
    match = HEADER.match(header)
    if not match:
        return [f"header must look like 'type(scope): subject' with type in {', '.join(TYPES)}"]
    errors = []
    if len(header) > MAX_HEADER:
        errors.append(f"header is {len(header)} characters, limit is {MAX_HEADER}")
    scope, subject = match["scope"], match["subject"]
    if scope and scope not in SCOPES:
        errors.append(f"unknown scope '{scope}', use one of: {', '.join(SCOPES)}")
    if subject[0].isupper():
        errors.append("subject must start in lowercase")
    if subject.endswith("."):
        errors.append("subject must not end with a period")
    if PAST_TENSE.match(subject) and not subject.startswith(("embed", "seed", "need", "feed", "speed")):
        errors.append("subject must use the imperative mood ('add', not 'added')")
    return errors


def message_errors(message: str) -> list[str]:
    lines = [line for line in message.splitlines() if not line.startswith("#")]
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        return ["message is empty"]
    errors = header_errors(lines[0])
    if len(lines) > 1 and lines[1].strip():
        errors.append("leave a blank line between the header and the body")
    long_lines = [n for n, line in enumerate(lines[2:], start=3) if len(line) > MAX_BODY_LINE and "://" not in line]
    if long_lines:
        errors.append(f"body lines longer than {MAX_BODY_LINE} characters: {long_lines}")
    return errors


def forbidden_terms_found(text: str) -> bool:
    checker = Path(__file__).with_name("check_forbidden_terms.py")
    result = subprocess.run([sys.executable, str(checker), "--stdin", "message"], input=text, text=True)
    return result.returncode != 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["--header"]:
        text = " ".join(argv[1:])
        errors = header_errors(text)
    else:
        text = Path(argv[0]).read_text()
        if text.startswith(("Merge ", "fixup! ", "squash! ")):
            return 0
        errors = message_errors(text)
    if forbidden_terms_found(text):
        errors.append("message contains a forbidden term")
    for error in errors:
        print(f"commit message: {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
