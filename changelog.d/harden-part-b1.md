- **Julia git hooks and scripts handle multi-byte UTF-8 text, non-ASCII filenames, experiment
  repositories, custom test groups, rename diffs, and ISO-8601 timestamps reliably.** Error
  truncation in `explicit-imports.jl` and `format-tree.jl` uses character-safe `first(..., N)`
  so multi-byte UTF-8 characters do not raise `StringIndexError`, and `format-tree.jl` calls
  `JuliaFormatter.format` once per file in report-only mode. Git listings and diffs in
  `run-tests.jl`, `format-tree.jl`, `nfc.jl`, `mutants.jl`, and `pre-commit.jl` pass
  `-c core.quotePath=false` to disable octal escaping of non-ASCII filenames. `run-tests.jl`
  `state_code` emits `"began"` and skips only the package-load callback when `Project.toml` lacks
  `uuid` or `name`, and `mutate.jl --warm` resolves a leading `full` unit as the full suite and
  other units with custom groups from `test/ci-groups.toml` via `RunTests.group_names(pkg)`.
  `pre-commit.jl` `added_lines` pins `diff.noprefix=false`, `diff.mnemonicPrefix=false`,
  `--src-prefix=a/`, and `--dst-prefix=b/`, decodes C-quoted `+++ "b/..."` path headers, and
  filters `@@` hunks by `diff --git` / `+++` headers before hunk bodies. `transcripts.jl`
  `minutes` parses whole-second and fractional-second ISO-8601 timestamps (including lowercase `z`
  and hour-only or hour-minute offsets) without fixed byte slicing, and `instructions.jl`
  `runs_tsv` filters rows by the half-open `[from, to)` window using parsed UTC timestamps in
  `inwindow`.
