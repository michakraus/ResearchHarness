- **The guard refuses a `git commit` that skips its hooks, on every frontend.** `--no-verify`,
  its prefixes from `--no-veri`, `-n` in a cluster such as `-an`, and a `-c core.hooksPath` before
  the subcommand all count. A `git push --no-verify` passes only when every commit that it adds
  to a destination branch, counted against the remote-tracking ref of that branch, changes
  `.githooks/`, `.github/` and `codecov.yml` alone, so the suite that the pre-push hook skips
  cannot miss a source change. A push to a branch with no remote-tracking ref is denied, and so is
  one whose destination a `-c`, `GIT_DIR` or the push configuration can move, and the refspec `:`.
- **The `gh pr create` check reads the body of the pull request.** It denies a body, from
  `--body` or the file of `--body-file`, that holds a local path or a closing keyword before an
  issue, unless a marker line of the body allows that kind; a body file that it cannot read is
  denied too.
- **Two ast-grep rules of severity error: `test-wall-clock` and `abstract-field`.** The first
  finds a `@test` that reads the clock, the second a field of a `struct` in `src/` or `ext/` whose
  type is abstract, such as `Any`, `Vector` or `AbstractArray{<:Real}`; `Union{Nothing, X}` passes.
- **`githooks/check.jl` holds the checks that read a diff, and a new CI job `static` runs it on
  each pull request.** Its stage `changelog` requires a CHANGELOG entry, a fragment or the trailer
  `Changelog: none` for a change of `src/`, `ext/` or `Project.toml` outside `[compat]`; its stage
  `tense` finds an added line of a comment, a docstring or a docs page that dates the text. The
  pre-commit hook runs the tense stage on the staged diff, as a warning. `harness githooks --apply`
  and `harness workflows --apply` install the file and the job.
