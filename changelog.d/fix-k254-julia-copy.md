- **The copy of a package is Julia's own `readdir` and `cp`, not rsync, so it no longer stops at
  its destination in a sandbox that refuses rsync's `change_dir` (K254).** In such a sandbox,
  rsync, Homebrew's and the system's alike, cannot enter a new directory under
  `~/Research/.scratch`, even after a `cd` into it, while a Julia `cp` writes there; `mutate.jl`,
  `pins.jl`, `run-tests.jl` and `dispatch-delta.jl` stopped at their copy, and the critics copied
  by hand. The new `scripts/copy-tree.jl` holds the copy, `copy_tree`, and its patterns,
  `LEFT_OUT`: `.git`, `.claude`, `.githooks` and each name whose read the sandbox denies, at any
  depth and in any case of its letters, matched before any `stat`. The four scripts call it in
  place of `copy_command`, and the critic's copy in *A warm session for probes* of
  `skills/build-part/evidence.md` is `julia --startup-file=no ~/Research/Harness/scripts/copy-tree.jl <worktree> <round directory>/tree`.
  rsync is no longer a dependency: `harness setup` and `harness doctor` no longer name it. The
  cases of `harness test script_cases` read `LEFT_OUT` and check it against the fixture and each
  `Read(**/…)` entry of the settings; `run-tests-test.jl` runs the copy.
