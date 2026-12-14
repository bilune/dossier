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

    def test_takes_the_last_review_object(self) -> None:
        _, findings = post_review.parse(STRICT + STRICT.replace("First", "Second"))
        self.assertEqual(findings[0]["title"], "[P2] Second")

    def test_fails_closed_without_a_review_object(self) -> None:
        with self.assertRaises(post_review.UnparseableReview):
            post_review.parse("codex\nLooks good to me.\n")

    def test_fails_closed_without_a_findings_list(self) -> None:
        with self.assertRaises(post_review.UnparseableReview):
            post_review.parse('codex\n{\n  "summary": "x"\n}\n')

    def test_ignores_locations_outside_the_repository(self) -> None:
        finding = {"code_location": {"absolute_file_path": "/elsewhere/x.py", "line_range": {"end": 1}}}
        self.assertIsNone(post_review.location(finding))


if __name__ == "__main__":
    unittest.main()
