- **Extract inline `selftest()` from `adapters/antigravity/adapter.py` into `tests/adapters/antigravity.py`.**
  `selftest()`, all Antigravity test functions and helpers, test-only constants (`FIXTURES`,
  `MCP_DEADLINE_S`, `SPECIAL`, `EXAMPLE_TIERS`, `ANTIGRAVITY_TABLE`, `ROUND5`), and test-only
  imports (`contextlib`, `importlib`, `io`, `random`, `subprocess`, `sys`, `tempfile`, `Callable`,
  `fsutil`, and inline `install_cases`/`tomllib` imports) move from
  `adapters/antigravity/adapter.py` into `tests/adapters/antigravity.py`, while `rule_matches` and
  every member of `frontends.MEMBERS` (`NAME`, `TEMPLATES`, `register`, `plan`, `RESTART`) stay in
  `adapters/antigravity/adapter.py` with identical runtime behaviour.
  `tests/adapters/antigravity.py` loads the adapter via `frontends.adapter("antigravity")`, keeps
  the `antigravity` part name and 51-part discovery list in `harness test`, and meets strict
  `ruff` and `basedpyright` checks without `# noqa`, `# type: ignore`, or `cast("Any", ...)`.
  `pyproject.toml` shrinks `adapters/antigravity/adapter.py` in
  `[tool.ruff.lint.extend-per-file-ignores]` from 15 codes to 5 (`E501`, `FBT002`, `PLR0912`,
  `PTH112`, `PTH118`), and `.basedpyright/baseline.json` shrinks by 692 entries (from 4,971 to
  4,279; `adapters/antigravity/adapter.py` from 876 to 184) with zero entries for
  `tests/adapters/antigravity.py`.
