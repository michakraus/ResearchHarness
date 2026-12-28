- **In a test round, a defect that the branch causes waits for the next PASS.** The rule holds for a
  reproduced defect in code that a critic lists without blocking on it, also outside every clause.
  At that PASS the defect takes the route that `build-part` gives to such a defect of a passing
  critic, so it does not become a follow-up issue only because the round writes tests.
- **`part-critic` gives each blocking defect a cause**, from the list of `julia-critic` and
  `python-critic`. The dispatcher of `build-part` reads it to choose the next step.
- **`build-part` lists the open issues for a spec bundle with a command that the guard accepts.** The
  command redirected the output of `gh`, which then ran in the sandbox without its token. `harness
  test` fails on each line with a `gh` or `glab` command in the `bash` blocks of `agents/`,
  `skills/` and `instructions/` that the guard refuses for this reason.
- **`harness test` ties the two routes for wrong code in a test round to their conditions**, and
  reports the loss of the case of a second FAIL in a row that only lacks evidence, and of the stop
  after the round that follows a test round.
- **The example plan of the documentation states the range of its numerical clause.**
- **The edge catalogue gains two entries on rule text**: one rule that several passages state, and a
  phrase check that leaves out the condition or the verb.
