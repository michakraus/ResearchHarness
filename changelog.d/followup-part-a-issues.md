- **A part of `build-part` waits for the user when the CI run of its pull request does not start.** A
  job that runs only on a pull request is skipped in a manual run, so the round had no way to end.
  When no run has started 10 minutes after the push, the state cell names the missing jobs, and the
  skill goes on with the next part. A part of `build-reviewed` has no pull request before its finish,
  so such a job waits for the finish there. When a CI job fails on that pull request, the skill starts
  one fix round; a job that fails after it goes to the user.
- **The arbitrator gets the head and the output of a gate or a CI job that fails after a PASS.** Its
  inputs named only the heads of the critic rounds and the failures of the suite.
- **`build-reviewed` runs the pull-request command that a finish builder of Antigravity or oh-my-pi
  returns**, by step 7 of `build-part`, and writes the result of the command into the state cell.
- **`harness test` reports the loss of more clauses of the round rules of `build-part`**, such as the
  end of the wait at CodeRabbit's limit and the reviewed head of a comment. Each of them could go
  with no failing test.
