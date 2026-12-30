- **Extract inline `selftest()` suites from six `lib/harness/` modules and move `script_cases.py` to `tests/harness/`.**
  `selftest()`, test-only helpers, test-only constants, and test-only imports move out of
  `lib/harness/{githooks,providers,frontmatter,network,environment,dotfiles_kit}.py` into
  `tests/harness/{githooks,providers,frontmatter,network,environment,dotfiles_kit}.py` (dropping the
  `githooks_cases` import from `lib/harness/githooks.py`, moving `KEYED` and `keyed` out of
  `lib/harness/providers.py` with local equivalents in `tests/harness/sandbox.py`, and keeping
  `outside_syntax` and its syntax tables in `lib/harness/environment.py`), and the test-only module
  `lib/harness/script_cases.py` moves completely to `tests/harness/script_cases.py` (removing
  `"script_cases"` from `lib/harness/cli.py` `MODULE_NAMES`, updating `lib/harness/testrun.py`'s
  `cli.modules()` count from 35 to 34, and updating `docs/src/harness-command.md`,
  `docs/src/components/scripts.md`, `docs/src/development.md`, `lib/harness/sources.py`, and
  `lib/harness/githooks_cases.py`). All 51 part names and case counts in `harness test` stay
  unchanged, every new `tests/harness/*.py` suite passes strict `ruff` and `basedpyright` checks
  with zero `# noqa`, `# type: ignore`, or `cast("Any", ...)`, `pyproject.toml` removes
  `dotfiles_kit`, `environment`, `frontmatter`, `providers`, and `script_cases` from
  `per-file-ignores`, removes `lib/harness/dotfiles_kit.py` from `extend-per-file-ignores`, and
  shrinks four other `extend-per-file-ignores` entries (`environment.py`, `frontmatter.py`,
  `network.py`, and `providers.py`), and `.basedpyright/baseline.json` shrinks from 4,279 to 3,985
  errors (`lib/harness/environment.py` removed completely) with zero `tests/` entries.
