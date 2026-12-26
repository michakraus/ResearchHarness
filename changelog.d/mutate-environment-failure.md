- **`mutate.jl` reports UNKNOWN, not CAUGHT, where no test saw the mutant.** A test environment
  that did not load, or a mutant that stopped the package from loading, made `run-tests.jl` exit 1,
  which read as a kill. The test process now records whether the tests began and whether the package
  loads (`RUN_TESTS_STATE`), and the cold runs decide from that record, as the warm mode already
  does for a file that does not load. `pins.jl` reads the same record, so a base that does not load
  is UNKNOWN and no longer FAILS. A smoke mutant that stops the package from loading does not stop
  the list: every warm kill then runs again cold, because a warm worker does not load the package
  again. A result file that an earlier version wrote keeps its CAUGHT for a mutant that stops the
  package from loading: delete the file, which the `result:` line names, and run the list again.
- **A mutant copy leaves out a manifest in `test/` that git does not track.** `TestEnv` merges
  `test/Manifest.toml` into the test environment and can stop with `can not merge projects`. The
  tree hash leaves the file out too, so a plain run does not keep a verdict that was found beside
  such a manifest; `--only` keeps it, so delete the result file or run the list without `--only`.
- **The edge catalogue of `build-part` names two edges of numerical tests:** distinct values from
  `hash` on each supported Julia, and reference tables whose rounding-sensitive cells are found by
  moved starts only.
