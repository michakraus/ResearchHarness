- **Extract inline `selftest()` suites from `setup`, `sandbox`, `jobsandbox`, and `profile` into `tests/harness/`.**
  Inline `selftest()` functions, test-only helpers, test-only constants, and test-only imports are
  moved out of `lib/harness/setup.py`, `lib/harness/sandbox.py`, `lib/harness/jobsandbox.py`, and
  `lib/harness/profile.py` into `tests/harness/{setup,sandbox,jobsandbox,profile}.py`, preserving
  every part name and test case in `harness test`. `lib/harness/sandbox.py` drops its test-only
  `install_cases`, `fsutil`, and `jsonio` imports, `lib/harness/install.py` loads
  `install_file_cases` from `tests/harness/sandbox.py`, `lib/harness/testrun.py` switches its
  inline/external overlap check from `profile` to `units`, and `pyproject.toml` shrinks
  `lib/harness/profile.py` in `[tool.ruff.lint.extend-per-file-ignores]` to `["E741", "RUF005"]`.
