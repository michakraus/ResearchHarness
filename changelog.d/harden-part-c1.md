- **Add lazy CLI subcommand dispatch, external `tests/` discovery in `harness test`, and
  test-free `jsonio.py` modules.** `lib/harness/cli.py` dispatches known top-level subcommands
  through a lazy table (`SUBCOMMANDS`) so invocations such as `harness get home` import only their
  owning module instead of loading all 31 modules in `cli.MODULES` and all four frontend adapters,
  while preserving `cli.modules()`, `--help`, `strict.py` mocks, and broken-adapter exit 2 on paths
  that load adapters (`--help`, fallback registration, adapter subcommands, and `install`).
  `lib/harness/frontends.py` moves single-adapter loading into `adapter(name)` so adapter
  subcommands and `--part <adapter>` load only the requested adapter, and accepts external adapter
  suites in `tests/adapters/<frontend>.py` while enforcing exactly one `selftest` location (inline
  or external). `lib/harness/forge.py` defers its `install_cases` import to its test helper so
  `harness.forge` cold-imports without a circular import. `lib/harness/testrun.py` discovers
  external `selftest()` suites under `tests/harness/`, `tests/adapters/`, and
  `tests/guard/test_*.py` (`guard:<name>`), loads `--part` targets lazily, rejects duplicate
  external part names and inline/external or built-in `sweep` collisions, and maps `tests/` paths
  and `hooks/guard/jsonio.py` in `OWNERS`. Inline `selftest()` code is removed from both
  `lib/harness/jsonio.py` and `hooks/guard/jsonio.py` (which stay stdlib-only and byte-for-byte
  identical) and moved to `tests/harness/jsonio.py` and `tests/guard/test_jsonio.py`, with `tests/`
  checked under strict `ruff` and `basedpyright`.
