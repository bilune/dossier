import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import adr  # noqa: E402

TEMPLATE = (Path(__file__).parent.parent.parent / "docs/adr/template.md").read_text()


def record(number: str, title: str = "Use a thing", **fields: str) -> str:
    meta = {"status": "accepted", "date": "2026-01-02", "deciders": "[maintainers]"}
    meta |= {"supersedes": "[]", "superseded-by": "null"} | fields
    front = "\n".join(f"{key}: {value}" for key, value in meta.items())
    return f"---\n{front}\n---\n\n# {number} {title}\n"


class AdrCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        adr.ADR_DIR.mkdir(parents=True)
        adr.TEMPLATE.write_text(TEMPLATE)

    def tearDown(self) -> None:
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def write(self, name: str, text: str) -> None:
        (adr.ADR_DIR / name).write_text(text)
        adr.INDEX.write_text(adr.render_index())

    def test_accepts_a_valid_supersession_pair(self) -> None:
        self.write("0001-old.md", record("0001", status="superseded", **{"superseded-by": "0002"}))
        self.write("0002-new.md", record("0002", supersedes="[0001]"))
        self.assertEqual(adr.errors(), [])

    def test_rejects_a_dangling_superseded_by(self) -> None:
        self.write("0001-old.md", record("0001", status="superseded", **{"superseded-by": "0009"}))
        self.assertTrue(any("does not list 0001" in e for e in adr.errors()))

    def test_rejects_self_and_forward_supersession(self) -> None:
        self.write("0001-a.md", record("0001", status="superseded", supersedes="[0002]", **{"superseded-by": "0002"}))
        self.write("0002-b.md", record("0002", status="superseded", supersedes="[0001]", **{"superseded-by": "0001"}))
        self.assertTrue(any("only supersede earlier" in e for e in adr.errors()))

    def test_rejects_compact_and_week_dates(self) -> None:
        for date in ("20261214", "2026-W25-1"):
            self.write("0001-x.md", record("0001", date=date))
            self.assertTrue(any("real YYYY-MM-DD" in e for e in adr.errors()), date)

    def test_escapes_pipes_in_index_titles(self) -> None:
        self.write("0001-x.md", record("0001", title="Use a | b"))
        self.assertIn("| Use a \\| b |", adr.render_index())

    def test_rejects_malformed_metadata(self) -> None:
        self.write("0001-x.md", record("0001", deciders="[", date="2026-02-30"))
        problems = " ".join(adr.errors())
        self.assertIn("deciders", problems)
        self.assertIn("real YYYY-MM-DD", problems)

    def test_rejects_a_misnamed_record(self) -> None:
        self.write("0001_x.md", record("0001"))
        self.assertTrue(any("must be named" in e for e in adr.errors()))

    def test_requires_the_first_h1_to_carry_the_number(self) -> None:
        self.write("0001-x.md", record("0001").replace("# 0001 Use a thing", "# Wrong\n\n## 0001 Use a thing"))
        self.assertTrue(any("first H1" in e for e in adr.errors()))

    def test_ignores_h1_lines_inside_code_fences(self) -> None:
        text = record("0001").replace("# 0001 Use a thing", "# Wrong\n\n```\n# 0001 Example\n```")
        self.write("0001-x.md", text)
        self.assertTrue(any("first H1" in e for e in adr.errors()))

    def test_new_refuses_while_numbering_has_a_gap(self) -> None:
        self.write("0001-x.md", record("0001"))
        self.write("0003-y.md", record("0003"))
        with self.assertRaises(SystemExit):
            adr.new("y")
        self.assertEqual((adr.ADR_DIR / "0003-y.md").read_text(), record("0003"))

    def test_new_creates_the_next_record_with_the_title_verbatim(self) -> None:
        self.write("0001-x.md", record("0001"))
        path = adr.new("Use `pwd` for paths")
        self.assertEqual(path.name, "0002-use-pwd-for-paths.md")
        self.assertIn("# 0002 Use `pwd` for paths", path.read_text())


if __name__ == "__main__":
    unittest.main()
