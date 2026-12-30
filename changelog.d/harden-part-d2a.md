- **Consolidate shared adapter helpers in `frontends` and fold OpenCode `EXTRA:` paths.** Shared
  helpers for MCP configuration (`KAIMON_URL`, `kaimon_token`, `merge_mcp`, `lean_lsp_entry`),
  JSON/file reading (`json_value`, `json_object`, `read_regular`), path-list interpreter injection
  (`interpreted`), generated-agent headers (`generated_comment`), and model-table validation
  (`validate_council`, `validate_context_limits`) now live once in `lib/harness/frontends.py`, so
  the Claude Code adapter no longer cross-loads the Antigravity adapter. OpenCode's `EXTRA:`
  detection now folds paths with `install.fold()`, preventing false `EXTRA:` reports on case- or
  Unicode-normalisation mismatches on macOS.
- **Parse oh-my-pi fallback chains with `yaml.safe_load`.** `config_chains` in the oh-my-pi adapter
  replaces its hand-rolled indentation parser with `yaml.safe_load`, reading inline empty chains
  such as `[]`, returning an empty mapping on unparseable or deeply nested YAML (`yaml.YAMLError`,
  `ValueError`, `RecursionError`) or non-mapping documents and tables, and ignoring non-string
  keys, non-list chain values, and non-string chain entries.
- **Deduplicate version comparisons between `doctor` and `setup`.** `lib/harness/setup.py` reuses
  `numbers` and `meets` from `lib/harness/doctor.py`, whose `meets` now accepts both dotted version
  strings and integer tuples and returns `True` on an empty minimum list. `harness test --changed`
  maps edits of `lib/harness/doctor.py` to both `doctor:*` and `setup`.
- **Replace dynamic `exec(compile(...))` loads of `bin/harness` with `SourceFileLoader`.**
  `install.boot()`, `githooks/pre-commit-wiki`, and `.github/workflows/test.yml` load
  `bin/harness` through `importlib.machinery.SourceFileLoader` instead of `exec(compile(...))`,
  removing the `S102` lint suppression for `lib/harness/install.py` while keeping
  `githooks/pre-commit-wiki` within the closed Python 3.0 syntax subset.
