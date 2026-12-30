- **Extract inline `selftest()` suites from 12 `lib/harness/` modules into `tests/harness/`.**
  Inline `selftest()` functions, test-only helpers, and test-only imports are moved out of the 12
  already-strict modules (`wikilint`, `changelog`, `protection`, `worktree`, `mutate`, `ownedjson`,
  `strict`, `autocommit`, `forge`, `update`, `fsutil`, and `fmt`) into matching external suites
  under `tests/harness/<name>.py`, preserving every part name and test case in `harness test`.
  Moving the test helpers removes the `install_cases` and `fsutil` imports from
  `lib/harness/forge.py` and test-only imports (`strict`, `environment`, `install`, `unittest.mock`)
  from the remaining production modules, and `pyproject.toml` drops the orphaned ruff
  `per-file-ignores` entries (`changelog`, `protection`, `strict`, `update`) and
  `extend-per-file-ignores` entries (`lib/harness/changelog.py`, `lib/harness/protection.py`).
