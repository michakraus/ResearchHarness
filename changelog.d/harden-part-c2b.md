- **Extract inline `GROUPS` and `selftest()` from `lib/harness/doctor.py` into `tests/harness/doctor.py`.**
  All doctor test groups (`minimum`, `linux`, `darwin`, `exit`, `process`), `GROUPS`, `selftest()`,
  test-only helpers (`Fixture`, `stub`, `stubs`, `manifest`, `opencode_documents`, the
  `opencode_agents` fixture builder — while `Doctor.opencode_agents` remains a production method in
  `lib/harness/doctor.py` — `below`, `*_cases`, `level_two`, `fix_problems`), test constants, and
  test-only imports (`json`, `shlex`, `fsutil`, `unittest.mock`, `Collection`, `TypedDict`,
  `Unpack`) move from `lib/harness/doctor.py` to `tests/harness/doctor.py` (with unused `Any`
  removed and `Result` switching from `namedtuple` to `typing.NamedTuple`), keeping every
  `doctor:<group>` part name and case count identical while still refusing bare `--part doctor`.
  `lib/harness/testrun.py` loads `tests/harness/doctor.py` via `importlib.util.spec_from_file_location`
  with `sys.modules` caching, validates that `GROUPS` maps non-empty strings to callables and
  `selftest` is callable, rejects inline `selftest` or `GROUPS` on `harness.doctor` alongside
  `tests/harness/doctor.py`, and maps `tests/harness/doctor.py` to `doctor:*` in `OWNERS`.
  `pyproject.toml` shrinks `lib/harness/doctor.py` in `[tool.ruff.lint.extend-per-file-ignores]`
  from 15 codes to 5 (`PLR0911`, `PTH112`, `PTH113`, `PTH116`, `RUF005`), and
  `.basedpyright/baseline.json` is regenerated with zero entries for `tests/harness/doctor.py`.
