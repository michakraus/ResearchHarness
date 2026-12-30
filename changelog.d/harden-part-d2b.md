- **Extract shared launcher shell helpers into `sandbox/lib.sh`.** `sandbox/agentbox` and
  `sandbox/claudex` now share `refuse_as`, `resolve`, `absolute`, and `reject_settings` from
  `sandbox/lib.sh` instead of duplicating `resolve()` and option/path checks, sourcing the sibling
  `lib.sh` first (`${0%/*}/lib.sh`, or `./lib.sh` on slashless invocation when `./$0` exists) with
  fallback to `~/.config/research-harness/sandbox/lib.sh` and exiting 2 with a diagnostic on stderr
  when neither exists, without assigning any top-level shell variable outside subshells.
  `lib/harness/sandbox.py` `plan_files()` installs `sandbox/lib.sh` at
  `~/.config/research-harness/sandbox/lib.sh` whenever any frontend is chosen.
- **Unify hostname, port, owner, and store-line validation across `network`, `forge`, and
  `agentbox`.** `lib/harness/network.py` defines `LOWER_LABEL` and `LOWER_HOST` (forbidding
  trailing hyphens in any label) and validates `deny` ports with `FRONTEND_PORT` and `MAX_PORT`
  (rejecting leading-zero ports such as `:080`, removing the literal `65536`, and dropping
  `network` from `[tool.ruff.lint.per-file-ignores]` in `pyproject.toml`, relating to `#866`).
  `lib/harness/forge.py` reuses `network.LOWER_HOST` and aligns `LINE` to reject `%` and NUL bytes
  in `<user>` and restrict `<token>` to `[A-Za-z0-9_.-]+`. `sandbox/agentbox` shares host, owner,
  NUL-byte, and store-line validation across `headers()`, `take()`, and `gitlab()`, rejecting
  trailing-hyphen host labels (`*[-.]` and `*-.*`), invalid owners, NUL bytes on line 1, and
  tokens outside `[A-Za-z0-9_.-]+`.
