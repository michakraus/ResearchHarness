- **Julia git hooks and scripts handle multi-byte UTF-8 text, non-ASCII filenames, experiment
  repositories, custom test groups, rename diffs, and ISO-8601 timestamps reliably.** Error
  truncation in `explicit-imports.jl` and `format-tree.jl` uses character-safe `first(..., N)`
  so multi-byte UTF-8 characters do not raise `StringIndexError`, and `format-tree.jl` calls
  `JuliaFormatter.format` once per file in report-only mode. Git listings and diffs in
  `run-tests.jl`, `format-tree.jl`, `nfc.jl`, `mutants.jl`, and `pre-commit.jl` pass
  `-c core.quotePath=false` so non-ASCII paths are preserved verbatim. `run-tests.jl` `state_code`
  emits `"began"` and skips only the package-load callback when `Project.toml` lacks `uuid` or
  `name`, and `mutate.jl --warm` resolves custom groups from `test/ci-groups.toml` via
  `RunTests.group_names(pkg)`. `pre-commit.jl` `added_lines` pins `diff.noprefix=false` and
  `diff.mnemonicPrefix=false` and filters `@@` hunks by `diff --git` / `+++ b/` headers before hunk
  bodies. `transcripts.jl` `minutes` parses whole-second and fractional-second ISO-8601 timestamps
  without fixed byte slicing, and `instructions.jl` `runs_tsv` filters rows by the half-open
  `[from, to)` window.
