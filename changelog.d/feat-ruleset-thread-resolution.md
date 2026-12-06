- **The ruleset `main` of `harness ci-protection` blocks a merge while a review thread is
  unresolved.** It gains the rule `pull_request` with `required_review_thread_resolution` and no
  approving review, in every package, experiment and the Harness. The rule that each CodeRabbit
  comment has an answer before the merge held for 25 of the 39 loop pull requests that CodeRabbit
  reviewed in two weeks: all 14 others merged on GitHub, where no agent check runs. `build-part`
  step 7 and `julia-pr-shepherd` resolve each thread that they answer, with `resolveReviewThread`,
  which the guard passes. Run `harness ci-protection --apply` to write the rule. Your admin bypass
  stays.
