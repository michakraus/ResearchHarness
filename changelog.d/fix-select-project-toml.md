- **`run-tests.jl select` lists the test files that a diff reaches also where a `Project.toml`
  changed.** It printed only `full suite, Pkg.test()` there, so `mutate.jl` and `pins.jl`, which
  take their default units from the listing, answered "No unit to run.", and the named mutants of
  every part that changes `Project.toml` ran by hand with units typed in. `affected` still runs
  the full suite on such a diff; `select` prints that line and, below it, the files that the
  `src/`, `ext/` and `test/` paths of the diff reach. The new check in `run-tests-test.jl` takes
  the default units of `mutate.jl` on a repository whose diff changes `Project.toml` and a source
  file, and fails before the fix.
