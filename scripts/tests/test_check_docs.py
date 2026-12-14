import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import check_docs  # noqa: E402

TARGET = """# [Guide](index.md)

## Run `make up` first

## Notes

## Notes
"""


class BrokenLinksTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "guide.md").write_text(TARGET)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def problems(self, text: str) -> list[str]:
        source = self.dir / "index.md"
        source.write_text(text)
        return check_docs.broken_links(source)

    def test_accepts_existing_files_and_headings(self) -> None:
        text = "[a](guide.md) [b](guide.md#run-make-up-first) [c](guide.md#notes-1) [d](#top)\n\n# Top\n"
        self.assertEqual(self.problems(text), [])

    def test_derives_anchors_from_visible_heading_text(self) -> None:
        self.assertEqual(self.problems("[a](guide.md#guide)\n"), [])

    def test_rejects_a_missing_target_in_a_link_with_a_title(self) -> None:
        self.assertEqual(len(self.problems('[a](missing.md "Missing")\n')), 1)

    def test_rejects_a_missing_heading(self) -> None:
        self.assertEqual(len(self.problems("[a](guide.md#missing)\n")), 1)

    def test_rejects_a_missing_reference_definition_target(self) -> None:
        self.assertEqual(len(self.problems("See [the guide][g].\n\n[g]: missing.md\n")), 1)

    def test_ignores_links_inside_code(self) -> None:
        self.assertEqual(self.problems("`[a](missing.md)`\n\n```\n[b](missing.md)\n```\n"), [])


if __name__ == "__main__":
    unittest.main()
