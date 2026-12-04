- **Removed the stale `parse-error` paragraph from `githooks/pre-commit.jl`'s `lint` docstring.**
  `fatou 0.28.0` no longer reports false `parse-error` findings on `(@allocated for ... end)` or
  multiline `const` assignments; Stage 2 stays advisory for the remaining `unused-import` and
  `docstring-argument-mismatch` false positives and the 60 s time-box.
