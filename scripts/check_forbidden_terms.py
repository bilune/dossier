"""Fail when text contains a term that does not belong in this repository.

The terms are stored as SHA-256 digests of their normalized form so the list
itself never puts them in the tree. Text is normalized (accents stripped,
lowercased), split into tokens, and every 1- to 3-token sequence is hashed.

Usage:
  check_forbidden_terms.py                 scan every tracked and staged file
  check_forbidden_terms.py PATH...         scan the given files
  check_forbidden_terms.py --stdin LABEL   scan standard input (PR bodies, messages)
  check_forbidden_terms.py --digest TERM   print the digest to add a new term
"""

import hashlib
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

DIGESTS_FILE = Path(__file__).with_name("forbidden_terms.sha256")
TOKEN = re.compile(r"[a-z0-9]+(?:\.[a-z0-9]+)*")
MAX_NGRAM = 3


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def digest(term: str) -> str:
    return hashlib.sha256(" ".join(TOKEN.findall(normalize(term))).encode()).hexdigest()


def load_digests() -> set[str]:
    lines = DIGESTS_FILE.read_text().splitlines()
    return {line.strip() for line in lines if line.strip() and not line.startswith("#")}


def offending_lines(text: str, digests: set[str]) -> list[int]:
    hits = []
    for number, line in enumerate(normalize(text).splitlines(), start=1):
        tokens = TOKEN.findall(line)
        for size in range(1, MAX_NGRAM + 1):
            grams = (" ".join(tokens[i : i + size]) for i in range(len(tokens) - size + 1))
            if any(hashlib.sha256(g.encode()).hexdigest() in digests for g in grams):
                hits.append(number)
                break
    return hits


def repository_files() -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [Path(p) for p in listed.split("\0") if p and Path(p).is_file()]


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None


def main(argv: list[str]) -> int:
    if argv[:1] == ["--digest"]:
        print(digest(" ".join(argv[1:])))
        return 0
    digests = load_digests()
    if argv[:1] == ["--stdin"]:
        sources = [(argv[1] if len(argv) > 1 else "stdin", sys.stdin.read())]
    else:
        paths = [Path(p) for p in argv] if argv else repository_files()
        sources = []
        for path in paths:
            if path.resolve() == DIGESTS_FILE.resolve():
                continue
            sources.append((f"{path} (path)", path.as_posix()))
            sources.append((str(path), read_text(path) or ""))
    failures = [(label, line) for label, text in sources for line in offending_lines(text, digests)]
    for label, line in failures:
        print(f"{label}:{line}: forbidden term", file=sys.stderr)
    return 1 if failures else 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
