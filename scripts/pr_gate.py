"""Deterministic checks a pull request must pass before it is opened or merged.

Usage: pr_gate.py {pr|merge} --title TITLE --body-file FILE [--base origin/main]

Checks:
  - the title is a valid Conventional Commits header
  - title and body contain no forbidden terms
  - the body references an issue (Closes/Fixes/Refs #n) or carries "No-Issue: <reason>";
    required for feat and fix, a warning otherwise
  - behaviour changes carry an OpenSpec change (see BEHAVIOUR_PATHS), or "No-Spec: <reason>";
    the change validates strictly, and on merge it is archived with every task checked
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).parent
BEHAVIOUR_PATHS = ("apps/web/app/", "apps/web/lib/", "apps/web/db/migrate/", "python/src/", "contracts/", "country_packs/")
SPEC_TYPES = ("feat", "fix", "perf")
ISSUE_TYPES = ("feat", "fix")
CHANGES_DIR = "openspec/changes/"
ARCHIVE_DIR = CHANGES_DIR + "archive/"
ISSUE_REF = re.compile(r"\b(close[sd]?|fix(e[sd])?|resolve[sd]?|refs?)\s+#\d+", re.IGNORECASE)
SPEC_REF = re.compile(r"^Spec change:\s*`?([a-z0-9][a-z0-9-]*)`?", re.MULTILINE)
UNCHECKED_TASK = re.compile(r"^\s*- \[ \]", re.MULTILINE)


def run(*cmd: str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, input=stdin, capture_output=True, text=True)


def exemption(body: str, key: str) -> str | None:
    match = re.search(rf"^{key}:\s*(\S.*)$", body, re.MULTILINE)
    return match.group(1).strip() if match else None


def changed_files(base: str) -> list[str]:
    diff = run("git", "diff", "--name-only", f"{base}...HEAD")
    if diff.returncode:
        sys.exit(diff.stderr)
    return diff.stdout.split()


def is_behaviour_code(path: str) -> bool:
    return path.startswith(BEHAVIOUR_PATHS) and not path.endswith(".md")


def change_dirs(files: list[str]) -> tuple[set[Path], set[Path]]:
    active, archived = set(), set()
    for path in files:
        if path.startswith(ARCHIVE_DIR):
            archived.add(Path(*Path(path).parts[:4]))
        elif path.startswith(CHANGES_DIR) and len(Path(path).parts) > 3:
            active.add(Path(*Path(path).parts[:3]))
    return {d for d in active if d.is_dir()}, {d for d in archived if d.is_dir()}


def referenced_change(body: str) -> Path | None:
    match = SPEC_REF.search(body)
    if not match:
        return None
    name = match.group(1)
    candidates = [Path(CHANGES_DIR, name), *Path(ARCHIVE_DIR).glob(f"*-{name}")]
    return next((c for c in candidates if c.is_dir()), None)


def unchecked_tasks(change: Path) -> int:
    tasks = change / "tasks.md"
    return len(UNCHECKED_TASK.findall(tasks.read_text())) if tasks.exists() else -1


def check_title(title: str) -> list[str]:
    result = run(sys.executable, str(SCRIPTS / "check_commit_msg.py"), "--header", title)
    return [line for line in result.stderr.splitlines() if line] if result.returncode else []


def check_terms(title: str, body: str) -> list[str]:
    result = run(sys.executable, str(SCRIPTS / "check_forbidden_terms.py"), "--stdin", "pr", stdin=f"{title}\n{body}")
    return ["title or body contains a forbidden term"] if result.returncode else []


def check_issue(pr_type: str, body: str) -> list[str]:
    if ISSUE_REF.search(body):
        return []
    if reason := exemption(body, "No-Issue"):
        print(f"note: no linked issue ({reason})")
        return []
    message = "the body does not reference an issue (Closes #n) nor carry 'No-Issue: <reason>'"
    if pr_type in ISSUE_TYPES:
        return [message]
    print(f"warning: {message}")
    return []


def check_spec(mode: str, pr_type: str, body: str, files: list[str]) -> list[str]:
    behaviour = [f for f in files if is_behaviour_code(f)]
    if pr_type not in SPEC_TYPES and not behaviour:
        return []
    if reason := exemption(body, "No-Spec"):
        print(f"note: behaviour change without an OpenSpec change ({reason})")
        return []
    active, archived = change_dirs(files)
    if ref := referenced_change(body):
        (archived if ref.parts[2] == "archive" else active).add(ref)
    if not active and not archived:
        why = f"type '{pr_type}'" if pr_type in SPEC_TYPES else f"{len(behaviour)} behaviour files changed"
        return [f"{why}: add an OpenSpec change under {CHANGES_DIR} or state 'No-Spec: <reason>' in the body"]
    errors = []
    validation = run("openspec", "validate", "--all", "--strict", "--no-interactive")
    if validation.returncode:
        errors.append("openspec validate --all --strict failed:\n" + validation.stdout + validation.stderr)
    for change in sorted(active | archived):
        open_tasks = unchecked_tasks(change)
        if open_tasks < 0:
            errors.append(f"{change} has no tasks.md")
        elif open_tasks and mode == "merge":
            errors.append(f"{change}/tasks.md has {open_tasks} unchecked tasks")
        elif open_tasks:
            print(f"note: {change}/tasks.md has {open_tasks} unchecked tasks (required before merge)")
    if mode == "merge":
        errors += [f"{change} is not archived; run make spec-archive NAME={change.name}" for change in sorted(active)]
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("pr", "merge"))
    parser.add_argument("--title", required=True)
    parser.add_argument("--body-file", required=True, type=Path)
    parser.add_argument("--base", default="origin/main")
    args = parser.parse_args()
    body = args.body_file.read_text()
    pr_type = args.title.split("(")[0].split(":")[0].rstrip("!")
    files = changed_files(args.base)
    errors = [
        *check_title(args.title),
        *check_terms(args.title, body),
        *check_issue(pr_type, body),
        *check_spec(args.mode, pr_type, body, files),
    ]
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
