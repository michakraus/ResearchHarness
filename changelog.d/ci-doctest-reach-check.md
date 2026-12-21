- **Verify doctest reachability in the canonical `CI.yml` `doctest` job.** After `doctest(m)`, the
  job compares the `jldoctest` blocks reached by Documenter's module walk against the `jldoctest`
  fences written in `src/` per file, prints the `src/` and `docs/src/` counts, and fails on any
  mismatch so an un-included file or a detached docstring cannot pass silently behind
  `Pass 1 | Total 1`.
