- **`harness wiki-lint` checks the paths into `Formal/` and `Reports/`.** A backticked path that
  starts with one of them was no path to the lint, so a note could name a missing file there without
  a finding. A missing one is now a `path` WARN, and a line citation past the end of its file an
  ERROR. A Lean library keeps its sources in a directory of its own name, so a path that is
  relative to the repository resolves too: `Formal/A.lean` can name `Formal/Formal/A.lean`. A case
  of `repos.py` fails when a group or a fixed repository of `harness repos` is missing from the
  lint's list.

- **`private-data.md` says what `harness repos sync` covers.** The page said that it pulls and
  pushes every repository of the tree; without a selection it takes the packages and the
  experiments.
