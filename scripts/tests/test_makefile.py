import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).parent.parent.parent
INHERITED = ("MAKEFLAGS", "MAKEOVERRIDES", "MFLAGS", "MAKELEVEL", "TITLE", "BODY")


class MakefileArgumentsTest(unittest.TestCase):
    """Free-text arguments reach the scripts verbatim: neither make nor the shell evaluates them."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        shutil.copy(REPO / "Makefile", self.dir)
        shutil.copytree(REPO / "scripts", self.dir / "scripts")
        shutil.copytree(REPO / "docs/adr", self.dir / "docs/adr")
        self.env = {k: v for k, v in os.environ.items() if k not in INHERITED}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def make(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["make", "-s", *args], cwd=self.dir, env=self.env, capture_output=True, text=True)

    def test_adr_title_is_passed_unevaluated(self) -> None:
        title = "Document $(error boom) $HOME `pwd` 'q' \"q\" | x"
        result = self.make("adr-new", f"TITLE={title}")
        self.assertEqual(result.returncode, 0, result.stderr)
        created = sorted((self.dir / "docs/adr").glob("0*.md"))[-1]
        self.assertIn(f"# {created.name[:4]} {title}\n", created.read_text())

    def test_adr_new_without_a_title_prints_usage(self) -> None:
        result = self.make("adr-new")
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage", result.stderr)

    def test_arguments_do_not_reach_recipe_environments(self) -> None:
        (self.dir / "Makefile").write_text(
            (self.dir / "Makefile").read_text() + "\nprint-env:\n\t@printf '%s|%s' \"$${TITLE-}\" \"$$MAKEFLAGS\"\n"
        )
        result = self.make("print-env", "TITLE=leak")
        self.assertNotIn("leak", result.stdout)


if __name__ == "__main__":
    unittest.main()
