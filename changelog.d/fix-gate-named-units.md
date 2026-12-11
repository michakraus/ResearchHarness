- **`gate.jl` runs each named list on the test files that mirror the files its mutants edit.** The
  step ran `mutate.jl --warm` with no units, so `mutate.jl` took every test file that the diff
  against `origin/main` reaches. In a large package that is dozens of test files, the cold smoke
  mutant passed its time limit, and every named mutant became UNKNOWN: the gate exited 3 with no
  verdict. Now the units are `<path>.jl` for each `src/<path>.jl` of the list where
  `test/<path>.jl` exists. A file with no mirror gets the test files that name a name that the
  file alone defines, through their helpers too; where no test file names one, the test files
  that `run-tests.jl affected` selects for that file alone. A detail line in `gate.md` names the
  file and the rule. Only where neither rule gives a test file does the list keep the default
  units. A new option `--units <unit>`, repeatable, gives the units of every named list. The
  step's numbers in `gate.md` name its units. `gate-test.jl` checks the defined names, the
  mirrored units, both rules for a file with no mirror, the fallback, the override and the
  refusal of a bad `--units`.
- **A cold run of a mutant in `mutate.jl` stops at its first failing test.** It ran every unit
  after the first failure, so a mutant or a smoke mutant that one early test file caught still
  ran into the time limit of 600 s on the files after it and became UNKNOWN. Now the cold runs
  set `JULIA_TEST_FAILFAST`. The verdicts are the same: one failure is CAUGHT, and a SURVIVED
  runs every unit. `pins.jl` still runs every unit, so its output lists every failing test.
  `run-tests-test.jl` checks both.
