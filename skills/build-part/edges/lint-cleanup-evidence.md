# A lint cleanup — evidence

Full mechanisms, remedies, and attributions for `lint-cleanup.md`. Search by ID (`[LC-NN]`).

- **[LC-01]** a deleted unused binding whose right side was the only reader of a value computed further up,
  which is then computed and never read (N6, `FIELDS` in *Clear the remaining fatou findings*)
- **[LC-02]** a family of near-identical blocks that the task names by a count, while the section's `Files` glob
  matches fewer members than the count: the block outside the glob keeps its copy, and the branch's
  CHANGELOG then claims the whole family went. Find the family by its interface — `<: Cache{`,
  `function Cache(` — not by the glob (P43, *Rewrite the reduced basis packages*)
- **[LC-03]** a statement the section says stays, deleted with the guard it sat behind: a `@warn` or an
  `@assert` on the right of `show_status && …` reads as diagnostic output, but the audit that names
  it as a later part's defect makes it a thing to keep — the guard goes and the statement stays
  (B, the plan that revives the multisymplectic package)
- **[LC-04]** new code in a module that a generated suppression record covers: a per-file ignore table or a
  type-checker baseline written by the same branch suppresses by file and code, so the branch's own
  new lines pass with findings that the rule for new code forbids. Check the lines that the branch
  adds with the generated record removed (Q1 round 1, *Make the Harness enforce strict Python*)
- **[LC-05]** a `# noqa` that the branch writes on its own line: ruff honours it, so a check of the added lines
  with the generated records removed still passes. Run that check with `ruff check --ignore-noqa`,
  or count the added `# noqa` comments in the diff (G3d round 1 and verify 3, *Sandbox the agent
  frontends*)
