- **`run-tests.jl` fails a test run that a signal ends, and a cold run of `mutate.jl` calls such
  a mutant CAUGHT.** A Julia `Process` that a signal ends has exit code 0 and a nonzero
  `termsignal`, and both scripts read the exit code alone. So a test process that segfaulted,
  aborted or was killed printed PASS, and a mutant that crashed the tests read as SURVIVED.
  `run-tests.jl` now reads `success` for the one process and for each `--jobs` worker, and its
  log names each worker's signal. `mutate.jl` reads `success` for a coverage run, and a cold run
  returns 128 + the signal, as a shell reports it; so does `gate.jl` for each step it runs, so a
  step whose run a signal ends after a `Verdict: PASS` line is UNKNOWN, no longer PASS. The new
  checks in `run-tests-test.jl` end a test process with SIGKILL, in one process, in workers and
  under a mutant, and fail before the fix.
