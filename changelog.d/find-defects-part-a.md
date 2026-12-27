- **`build-part` reads CI and CodeRabbit in every critic round.** The skill opens a draft pull
  request before the critics of round 1, and a failed CI job or a CodeRabbit comment that names a
  defect goes to the fix builder beside the critics' defects, not to a loop that reopens after the
  PASS. This holds for each part that ends in a pull request, not only for a part with a spec-delta
  spec. A job that also fails on `main` is left out only when both runs show the same failing test or
  error, and a job that a manual run skips does not count as passed. A comment of a review of an
  earlier head counts only when it still holds. The wait for CodeRabbit ends 30 minutes after the
  last CI job, when a timer of the frontend's scheduler wakes the skill; in a frontend with no
  scheduler it ends with the critics, the suite and CI. It ends earlier at CodeRabbit's hourly limit,
  which the skill reads in the issue comments of the pull request, and the skill then asks for the
  review once more.
- **`build-part` merges `origin/main` into the branch before each critic round**, where the branch
  lacks a commit of it. A merge with a conflict goes to a builder, and the critic of the next verify
  round gets its remerge diff. After a PASS, the suite, the gate and CI decide on the merged head.
- **The builders finish a draft pull request.** `julia-builder`, `python-builder` and `part-builder`
  replace the body of the branch's pull request and leave `gh pr ready` to their caller; where the
  branch has none, they open one, with a `--title`. Under Antigravity and oh-my-pi they return the
  `gh pr edit` or the `gh pr create` command, which `build-part` runs. `build-part` marks the pull
  request ready when every CI job of the finished head passes.
- **`julia-pr-shepherd` asks CodeRabbit for one review after its last push.**
