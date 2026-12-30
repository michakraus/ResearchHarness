- **Extract inline `selftest()` suites from `adapters/{claude,opencode,omp}/adapter.py` into
  `tests/adapters/{claude,opencode,omp}.py`.** `selftest()`, all adapter test helpers and test-only
  constants (`MOVED` in `claude`, `FIXTURES` in `opencode`), and test-only imports move out of the
  three adapters into `tests/adapters/{claude,opencode,omp}.py`, while keeping all
  `frontends.MEMBERS` and cross-module production helpers (`claude.rule_matches`,
  `settings_template`, `render_source`, `roots`, `copies`, `matcher_cases`; `opencode.render_plugin`;
  `omp.guard_paths`, `render_rule`, `KAIMON_TIMEOUT_MS`) intact with identical runtime behaviour.
  Each new suite loads its adapter through `frontends.adapter("<name>")` with strict `Protocol`
  typing, keeps the exact 51-part discovery list in `harness test`, and passes stripped `ruff check`
  and `basedpyright --baselinemode=discard` with zero `# noqa`, `# type: ignore`, or
  `cast("Any", ...)`. `lib/harness/install_cases.py`'s `setup_guard_cases()` now loads
  `layer_cases`, `install_cases`, and `omp_cases` from `tests/adapters/{claude,opencode,omp}.py` via
  `importlib.util.spec_from_file_location` cached under `harness_test_adapters_<name>`,
  `tests/harness/testrun.py` updates `_scratch_overlap_cases` to use a synthetic inline adapter
  and updates `_scratch_adapter_location_cases` and `_scratch_adapter_edge_cases` to match
  `adapters/opencode/adapter.py` no longer defining inline `selftest()`, and
  `docs/src/components/adapters.md` and `docs/src/harness-command.md` reflect that adapters keep
  their test cases in `tests/adapters/<frontend>.py`. `pyproject.toml` narrows
  `"adapters/*/adapter.py"` in `[tool.ruff.lint.per-file-ignores]` to
  `"adapters/{antigravity,omp,opencode}/adapter.py" = ["PLR2004"]` and shrinks
  `extend-per-file-ignores` for `adapters/claude/adapter.py` (20 -> 9),
  `adapters/opencode/adapter.py` (15 -> 8), `adapters/omp/adapter.py` (12 -> 7), and
  `lib/harness/install_cases.py` (9 -> 8); `.basedpyright/baseline.json` shrinks from 3,301 to
  2,761 errors (-540) with zero `tests/` entries and zero new entries.
