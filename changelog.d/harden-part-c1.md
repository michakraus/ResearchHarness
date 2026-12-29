- **Add lazy CLI subcommand dispatch, external `tests/` discovery in `harness test`, and
  test-free `jsonio.py` modules.** `lib/harness/cli.py` dispatches known top-level subcommands
  through a lazy table (`SUBCOMMANDS`) so invocations such as `harness get home` import only their
  owning module instead of loading all 32 library modules and all four frontend adapters, while
  preserving `cli.modules()`, `--help`, `strict.py` mocks, and broken-adapter exit 2.
  `lib/harness/testrun.py` discovers external `selftest()` suites under `tests/harness/`,
  `tests/adapters/`, and `tests/guard/test_*.py` (`guard:<name>`), loads `--part` targets lazily,
  and maps `tests/` paths and `hooks/guard/jsonio.py` in `OWNERS`. Inline `selftest()` code is
  removed from both `lib/harness/jsonio.py` and `hooks/guard/jsonio.py` (which stay stdlib-only and
  byte-for-byte identical) and moved to `tests/harness/jsonio.py` and `tests/guard/test_jsonio.py`,
  with `tests/` checked under strict `ruff` and `basedpyright`.
