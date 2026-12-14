import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import post_review  # noqa: E402

REPO = post_review.REPO_ROOT

STRICT = f"""model: test-model
reasoning effort: high
codex
{{
  "findings": [
    {{
      "title": "[P2] First",
      "body": "Body one.",
      "priority": 2,
      "code_location": {{
        "absolute_file_path": "{REPO}/scripts/adr.py",
        "line_range": {{
          "start": 3,
          "end": 4
        }}
      }}
    }}
  ],
  "overall_explanation": "One problem."
}}
"""

UNESCAPED_QUOTE = STRICT.replace('"Body one."', '"Run `make x TITLE=\'a ` + "`pwd`" + `\'` here."')


PROSE = f"""exec
{{
  "findings": []
}}
codex
The change has one problem.

Full review comments:

- [P1] Fix the thing — {REPO}/scripts/adr.py:7-9
  First line of the body
  and its second line.

- [P3] Small nit — {REPO}/Makefile:3-3
  Nit body.
"""


class ParseTest(unittest.TestCase):
    def test_reads_strict_json(self) -> None:
        explanation, findings = post_review.parse(STRICT)
        self.assertEqual(explanation, "One problem.")
        self.assertEqual(post_review.location(findings[0]), ("scripts/adr.py", 4))

    def test_recovers_from_an_unescaped_quote(self) -> None:
        _, findings = post_review.parse(UNESCAPED_QUOTE)
        self.assertEqual(len(findings), 1)
        self.assertIn('"`pwd`"', findings[0]["body"])
        self.assertEqual(post_review.location(findings[0]), ("scripts/adr.py", 4))

    def test_reads_prose_findings_after_an_earlier_json_fixture(self) -> None:
        explanation, findings = post_review.parse(PROSE)
        self.assertEqual(explanation, "The change has one problem.\n\nFull review comments:")
        self.assertEqual([f["title"] for f in findings], ["[P1] Fix the thing", "[P3] Small nit"])
        self.assertEqual(findings[0]["body"], "First line of the body and its second line.")
        self.assertEqual(post_review.location(findings[0]), ("scripts/adr.py", 9))

    def test_reads_a_response_printed_twice_once(self) -> None:
        response = PROSE.split("codex\n", 1)[1]
        _, findings = post_review.parse(PROSE + response)
        self.assertEqual(len(findings), 2)

    def test_takes_the_last_response(self) -> None:
        _, findings = post_review.parse(STRICT + STRICT.replace("First", "Second"))
        self.assertEqual(findings[0]["title"], "[P2] Second")

    def test_fails_closed_without_a_final_response(self) -> None:
        with self.assertRaises(post_review.UnparseableReview):
            post_review.parse("exec\n{\n  \"findings\": []\n}\n")

    def test_accepts_an_explicit_no_findings_answer(self) -> None:
        self.assertEqual(post_review.parse("codex\nChecked everything.\nNo findings.\n")[1], [])

    def test_accepts_no_findings_at_the_end_of_the_last_sentence(self) -> None:
        self.assertEqual(post_review.parse("codex\nThe path resolves correctly. No findings.\n")[1], [])

    def test_fails_closed_when_the_marker_does_not_start_a_sentence(self) -> None:
        with self.assertRaises(post_review.UnparseableReview):
            post_review.parse("codex\nI cannot conclude No findings.\n")

    def test_fails_closed_on_prose_without_findings(self) -> None:
        with self.assertRaises(post_review.UnparseableReview):
            post_review.parse("codex\nLooks good to me.\n")

    def test_fails_closed_on_truncated_json(self) -> None:
        with self.assertRaises(post_review.UnparseableReview):
            post_review.parse('codex\n{\n  "findings": [\n')

    def test_fails_closed_when_a_json_finding_cannot_be_read(self) -> None:
        one_line = '    {"title": "[P1] X", "body": "say "hi"", "priority": 1},\n'
        response = UNESCAPED_QUOTE.replace('  "findings": [\n', '  "findings": [\n' + one_line, 1)
        with self.assertRaises(post_review.UnparseableReview):
            post_review.parse(response)

    def test_reads_prose_paths_with_spaces(self) -> None:
        _, findings = post_review.parse(PROSE.replace("scripts/adr.py", "docs/my notes.md"))
        self.assertEqual(post_review.location(findings[0]), ("docs/my notes.md", 9))

    def test_fails_closed_when_a_prose_bullet_has_no_location(self) -> None:
        with self.assertRaises(post_review.UnparseableReview):
            post_review.parse(PROSE.replace(f" — {REPO}/Makefile:3-3", ""))

    def test_fails_closed_without_a_findings_list(self) -> None:
        with self.assertRaises(post_review.UnparseableReview):
            post_review.parse('codex\n{\n  "summary": "x"\n}\n')

    def test_ignores_locations_outside_the_repository(self) -> None:
        finding = {"code_location": {"absolute_file_path": "/elsewhere/x.py", "line_range": {"end": 1}}}
        self.assertIsNone(post_review.location(finding))


if __name__ == "__main__":
    unittest.main()
