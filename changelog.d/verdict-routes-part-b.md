- **A critic round that fails only for lack of evidence gets a test round, not the arbitrator.** When
  every blocking defect has the cause `evidence`, `build-part` spawns a builder that writes tests and
  changes no code outside the tests. Such a FAIL does not count towards the second FAIL, `blocked` or
  the end of the second loop of a `fresh build`. A second one in a row goes to the arbitrator, and so
  does a test that shows wrong code after a verify round. A named mutant that survives in the gate
  or in a row of a critic's *Left for the dispatcher* counts as `evidence`. So does a test that
  cannot fail, or a surviving mutant, in a report of `part-critic`, which gives no causes.
- **`build-part` fixes a reproduced defect that a passing critic lists before the finish.** The
  defect gets a fix round and a verify round when it gives a wrong result inside the range of a
  clause and the branch causes it. The rule holds at every PASS. A FAIL on such a fix stops the loop
  after a ruling, and counts towards the second FAIL otherwise; a FAIL that only lacks evidence gets
  its test round first. A defect in code that the critic did not reproduce, that the
  branch does not cause, or that lies at a magnitude outside the range that a clause states becomes a
  follow-up issue. Every other reproduced defect in code or in a test that the branch causes still
  goes to the arbitrator, through the question of the finish builder.
- **The `arbitrator` narrows a numerical range itself.** It does so where the failing case overflows,
  underflows or is subnormal, neither the part nor its plan names an application that reaches a
  magnitude that the new range leaves out, and the behaviour on `NaN` and `Inf` stays. The decision
  names the old and the new range, and the pull request lists it. Every other narrower clause still
  waits for the user.
- **A numerical clause states the range of magnitudes at which it holds.** `plan-parts` asks for it,
  and the edge catalogue, the *Hostile inputs* of `evidence.md` and the probes of the `advisor` and
  the `arbitrator` stay inside it. Where a clause states no range, a critic probes at ordinary
  magnitudes and at `1e±8`.
