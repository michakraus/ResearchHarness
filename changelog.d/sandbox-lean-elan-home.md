- **Lean runs under `agentbox`.** The srt read allowlist of `sandbox/policy.toml` names `~/.elan`,
  elan's home with the Lean toolchains. Without it, every frontend under `agentbox` failed with
  `error: could not create home directory: '~/.elan'` on each `lean` and `lake`, and the `lean-lsp`
  MCP server, which runs inside srt there, could not start `lake serve`. The read is enough:
  `lake` and `lean` run with a read-only elan home. `settings/network.toml` adds the Lean hosts to
  `infrastructure`: Lake's Reservoir index (`reservoir.lean-lang.org`), Mathlib's build cache
  (`cache.mathlib.org`) and the four search services of `lean-lsp-mcp` (`leansearch.net`,
  `loogle.lean-lang.org`, `lean-lsp-proxy.leanfinder.workers.dev`, `leanpremise.net`), so that a
  sandboxed command and every `agentbox` frontend reach them. elan's release host is not listed:
  elan installs no toolchain inside the sandbox, where its home is read-only. Antigravity's own
  terminal sandbox, which mounts only the workspace, still hides `~/.elan`; this change does not
  reach it.
