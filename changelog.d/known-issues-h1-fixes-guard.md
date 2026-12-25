- **The `gh api` guard check keeps the strongest verdict across compound commands (K119).**
  `verdict_of` in `hooks/guard/gh_api_writes.py` now accumulates verdicts with `strongest` across
  every `gh api` and `glab api` part instead of returning on the first `ask` or `foreign`, so a
  compound command such as a `POST` followed by a `DELETE` is refused instead of asking.
- **The worktree hook refuses NUL bytes in `WorktreeRemove` paths and non-ASCII digits in manifest
  versions cleanly (K172, K191).** `remove` in `hooks/worktree.py` rejects a `worktree_path`
  containing a NUL byte with `Refusal` before `Path.resolve()`, avoiding an unhandled `ValueError`
  traceback, and `parse_version` requires ASCII digits (`p.isascii() and p.isdigit()`) so
  non-ASCII digit characters such as `"1.²"` return `None` instead of crashing `copy_manifest`.
- **`srt_settings` raises `HarnessError` for an unknown frontend (K137).** `lib/harness/sandbox.py`
  now checks `frontend not in policy.frontends` before indexing `policy.frontends`, reporting a
  one-line refusal instead of a bare `KeyError`.
- **`agentbox` validates the worktree broker's port range in the C locale, with regression coverage
  for the 5-second wait loop and locale collation (K271, K272, K273).** `address()` in
  `sandbox/agentbox` sets `LC_ALL=C` so its bracket patterns stay locale-independent and rejects
  empty, leading-zero, non-digit, over-5-digit, zero, and above-65535 ports. `broker_cases` in
  `lib/harness/sandbox.py` adds port boundary cases (`0`, `1`, `65535`, `65536`, `99999999`), a
  counting `sleep` stub verifying 50 iterations of `sleep 0.1`, and `LC_ALL=en_US.UTF-8` checks.
