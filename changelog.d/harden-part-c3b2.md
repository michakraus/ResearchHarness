- **Extract inline `selftest()` suites from the final six non-reserved `lib/harness/` modules into
  `tests/harness/`.** `selftest()`, test-only helpers, test-only constants, and test-only imports
  move out of `lib/harness/{docs,repos,skill_triggers,units,install,testrun}.py` into
  `tests/harness/{docs,repos,skill_triggers,units,install,testrun}.py` (`lib/harness/sweep.py`
  retains inline `selftest()` as the reserved built-in part), removing `sandbox_test_module()` and
  the test-only `install_cases` import from `lib/harness/install.py`, loading
  `tests/harness/sandbox.py`'s `install_file_cases` via `Protocol` in `tests/harness/install.py`,
  copying `tests/adapters/<frontend>.py` alongside `adapters/<frontend>/adapter.py` in
  `load_cases()` with a regression check for adapters whose `selftest()` lives externally, updating
  `_scratch_overlap_cases` in `tests/harness/testrun.py` to use a synthetic inline module instead of
  assuming `lib/harness/units.py` defines inline `selftest()`, and updating stale references in
  `lib/harness/cli.py`, `lib/harness/profile.py`, `tests/harness/sandbox.py`, and
  `docs/src/harness-command.md`. All 51 part names in `harness test` stay unchanged (`docs`,
  `repos`, `skill_triggers`, `units`, and `testrun` keep their exact case counts and `install` adds
  one case in `load_cases()`), every new `tests/harness/*.py` suite passes stripped `ruff check`
  and `basedpyright --baselinemode=discard` with zero `# noqa`, `# type: ignore`, or
  `cast("Any", ...)`, `pyproject.toml` removes `install`, `testrun`, and `units` from
  `per-file-ignores` and shrinks all six `extend-per-file-ignores` entries, and
  `.basedpyright/baseline.json` shrinks from 3,985 to 3,301 errors with zero `tests/` entries.
