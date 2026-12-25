- **The Julia pre-commit hook strips `GIT_GLOB_PATHSPECS`, `GIT_LITERAL_PATHSPECS` and
  `GIT_NOGLOB_PATHSPECS` when listing staged files (K154).** Both `githooks/pre-commit` and
  `staged()` in `githooks/pre-commit.jl` clear these pathspec variables around their `git diff
  --cached` calls so staged `.jl` files below the repository root are no longer skipped when any
  of the three variables is set in the environment.
- **`scripts/test-layout.jl` fixes group-name validation, prefix-pair line tracking, type
  inference and stale wording (K168, K171, K182, K183).** `CI_GROUP_NAME` now anchors the end of
  a group name with `\z` instead of `$` so names ending in a newline are rejected (K182);
  `tests_lines` selects the label child for prefix `(=>)(label, path)` pairs so D10 checks the
  label's line (K183); `ci_groups`, `ci_workflows` and `ci_once` assert `::Vector{String}` on TOML
  list conversions so their return types and `ci_options`'s infer concretely (K171); and three
  comments and docstrings now refer to "an empty selection" instead of "an empty `ARGS`" (K168).
