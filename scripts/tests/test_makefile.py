import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).parent.parent.parent


def make_dry_run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["make", "-n", "-C", str(REPO), *args], capture_output=True, text=True)


class MakefileArgumentsTest(unittest.TestCase):
    """Arguments reach the scripts verbatim: make must not expand them and the shell must not run them."""

    def test_adr_title_is_passed_unexpanded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for part in ("Makefile", "scripts", "docs/adr"):
                copy = shutil.copytree if (REPO / part).is_dir() else shutil.copy
                copy(REPO / part, Path(tmp, part))
            title = 'Use $HOME | `pwd` "q"'
            subprocess.run(["make", "-s", "-C", tmp, "adr-new", f"TITLE={title}"], capture_output=True, check=True)
            created = sorted(Path(tmp, "docs/adr").glob("0*.md"))[-1]
            self.assertIn(f"# {created.name[:4]} {title}\n", created.read_text())

    def test_adr_new_without_a_title_prints_usage(self) -> None:
        result = subprocess.run(["make", "-s", "-C", str(REPO), "adr-new"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage", result.stderr)

    def test_recipes_read_arguments_from_the_environment(self) -> None:
        recipe = make_dry_run("adr-new", "TITLE=Use $HOME").stdout + make_dry_run("pr", "TITLE=x", "BODY=y").stdout
        self.assertIn('"$ADR_TITLE"', recipe)
        self.assertIn('"$PR_TITLE"', recipe)


if __name__ == "__main__":
    unittest.main()
