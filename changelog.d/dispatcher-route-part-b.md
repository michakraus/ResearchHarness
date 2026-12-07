- **A run that one Bash call does not end goes to the dispatcher, from the builders and the
  critics.** Each loop agent's call-limit paragraph sends a test file, a mutant list, a selftest
  or a listing that one call under `timeout -k 10 160` does not end to *Left for the dispatcher*,
  whole, with its exact command, and runs it no second time in the round; a longer run splits at
  most by test file. The builders' template line names both cases: a run longer than 5 minutes in
  all and a run that one call does not end. `julia-critic`, `python-critic` and `part-critic` gain
  a block `### Left for the dispatcher`, one row per run with the clause or mutant it decides and
  the result that the verdict assumes; a PASS with rows holds on the condition of its rows.
  `build-part` runs each critic's rows after the critics return, in a context with no call limit:
  a result other than the expected one is a blocking defect of the round, and a row with no
  verdict is never a pass, as a gate exit of 3 is not. `build-reviewed` does the same for the
  `part-critic`'s rows, and `evidence.md` says that the critic runs its mutant list once. A case of
  `harness test script_cases` checks the route in the six agents and the two skills, and the
  agents page of the docs names it for `julia-builder` and `julia-critic`. The case's gaps are
  K268 and K269.
