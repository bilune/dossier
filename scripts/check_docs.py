"""Documentation checks: relative links and their heading fragments resolve, AGENTS.md files only
document what exists.

For every AGENTS.md: each `make <target>` it mentions in inline code must be a Makefile target, and each
backticked path in the first column of its Layout section table must exist (relative to that file).
"""

import re
import subprocess
import sys
from pathlib import Path

LINK = re.compile(r"(?<!!)\[[^\]]*\]\(<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\)")
LINK_TEXT = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
REFERENCE = re.compile(r"^ {0,3}\[[^\]]+\]:\s*<?([^>\s]+)>?", re.MULTILINE)
HEADING = re.compile(r"^#{1,6} +(.+?) *#*$", re.MULTILINE)
FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]*`")
MAKE_TARGET = re.compile(r"`make ([a-z][a-z0-9-]*)")
LAYOUT_SECTION = re.compile(r"^## Layout\n(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
LAYOUT_ROW = re.compile(r"^\| `([^`]+)` \|", re.MULTILINE)
SKIPPED_PREFIXES = (".claude/skills/openspec", ".agents/skills/openspec")


def markdown_files() -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "*.md"],
        capture_output=True, text=True, check=True,
    ).stdout.split("\0")  # fmt: skip
    return [Path(p) for p in listed if Path(p).is_file() and not p.startswith(SKIPPED_PREFIXES)]


def anchors(path: Path) -> set[str]:
    """GitHub heading anchors: lowercase, punctuation dropped, spaces to hyphens, repeats numbered."""
    counts: dict[str, int] = {}
    found = set()
    for heading in HEADING.findall(FENCE.sub("", path.read_text())):
        visible = LINK_TEXT.sub(r"\1", heading)
        text = INLINE_CODE.sub(lambda code: code.group(0)[1:-1], visible).lower()
        slug = re.sub(r"[^\w\- ]", "", text).replace(" ", "-")
        repeat = counts.get(slug, 0)
        found.add(slug if repeat == 0 else f"{slug}-{repeat}")
        counts[slug] = repeat + 1
    return found


def broken_links(path: Path) -> list[str]:
    text = INLINE_CODE.sub("", FENCE.sub("", path.read_text()))
    problems = []
    for target in LINK.findall(text) + REFERENCE.findall(text):
        if re.match(r"^[a-z]+:", target):
            continue
        file_part, _, fragment = target.partition("#")
        destination = path.parent / file_part if file_part else path
        if not destination.exists():
            problems.append(f"{path}: broken link to {target}")
        elif fragment and destination.suffix == ".md" and fragment not in anchors(destination):
            problems.append(f"{path}: link to {target} names a heading that does not exist")
    return problems


def make_targets() -> set[str]:
    database = subprocess.run(["make", "-pRrq", "-f", "Makefile", ":"], capture_output=True, text=True).stdout
    return set(re.findall(r"^([a-z][a-z0-9-]*):", database, re.MULTILINE))


def agents_file_problems(path: Path, targets: set[str]) -> list[str]:
    text = path.read_text()
    problems = [f"{path}: documents 'make {t}' but the Makefile has no such target"
                for t in sorted(set(MAKE_TARGET.findall(text)) - targets)]  # fmt: skip
    layout = LAYOUT_SECTION.search(text)
    for entry in LAYOUT_ROW.findall(layout.group(1) if layout else ""):
        if not (path.parent / entry.split(" ")[0]).exists():
            problems.append(f"{path}: layout lists '{entry}' but it does not exist")
    return problems


def main() -> int:
    targets = make_targets()
    files = markdown_files()
    problems = [p for f in files for p in broken_links(f)]
    problems += [p for f in files if f.name == "AGENTS.md" for p in agents_file_problems(f, targets)]
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
