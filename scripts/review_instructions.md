Review the changes on this branch as a senior reviewer of this repository. The change under review is
`git diff origin/main...HEAD`; read surrounding files as needed, but only report on that diff.

Focus on, in order:

1. Correctness: bugs, unhandled edge cases, broken error handling, race conditions.
2. Design: consistency with the decisions in docs/adr/ and the conventions in AGENTS.md
   (module boundaries, contracts, naming, where things live).
3. Readability: precise names, small cohesive units, dead code, speculative abstractions,
   comments that narrate what the code does instead of why (flag those for removal).
4. Tests: missing or weak tests for new behaviour, tests that cannot fail.
5. Deterministic checks: whether the change should be covered by a lint, schema or gate that is missing.

Report only actionable findings, most important first. Do not restate what the change does.

End your answer with one JSON object between a line containing only BEGIN_FINDINGS_JSON
and a line containing only END_FINDINGS_JSON, shaped like:
{"summary": "one paragraph", "findings": [{"severity": "P1", "path": "relative/path.py",
"line": 42, "title": "short title", "body": "what is wrong and how to fix it"}]}
Severity is P1 (must fix), P2 (should fix) or P3 (nit). Use "line": null when a finding is
not tied to one line of the diff. Use an empty findings list when there is nothing to report.
