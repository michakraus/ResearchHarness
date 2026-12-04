- **`harness wiki-lint` skips a prose tree that is not cloned.** Without a tree named, the lint
  stopped with `no such vault: Library` on a machine without `~/Research/Library`, so the wiki-lint
  pre-commit hook refused every commit in `Knowledge`, `Environment` and `Tasks` there. It now lints
  the trees of the four that are cloned and names the others in a line before the totals,
  `not cloned, so not linted: Library.`. A tree that is named must still exist, and a root with none
  of the four is an error.
