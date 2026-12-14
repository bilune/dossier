# Write an ADR

Use an ADR for a cross-cutting, long-lived decision with real alternatives. Behaviour belongs in an
OpenSpec spec instead.

1. `make adr-new TITLE="Use X for Y"` creates `docs/adr/NNNN-use-x-for-y.md` with `status: proposed`
   and refreshes the index.
2. Fill every section. "Considered options" lists the options you actually weighed; "Revisit when"
   names concrete triggers.
3. If the decision comes from an OpenSpec change, link the ADR from the change's `design.md`.
4. To replace an accepted ADR, write a new one with `supersedes: [NNNN]`, then set the old one to
   `status: superseded` and `superseded-by: NNNN`. Do not rewrite the old one's content.
5. Set `status: accepted` in the PR that implements the decision, then `make adr-index` and
   `make docs-check`.
