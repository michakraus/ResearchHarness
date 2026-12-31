- **Add `lib/harness/policy.py` and `tests/harness/policy.py` as the canonical security policy and
  cross-frontend invariant verifier.** The module defines typed secret read-deny and immutable
  control-path write-deny tables and compiles Antigravity URL grants, while its cases check Claude
  Code, OpenCode, oh-my-pi, Antigravity, macOS and Linux `srt` sandboxes, and Kaimon's `jobsandbox`
  against synthetic drift mutations.
- **Close six cross-frontend secret read-deny gaps across all four frontends and OS sandboxes.**
  `~/.config/anthropic/credentials`, `~/.gemini/jetski-standalone-oauth-token`,
  `~/.config/claudex/.claude.json`, `~/.gemini/config/mcp_config.json`, `~/.cache/gh`, and
  `~/.cache/kaimon/sessions.json` are read-denied across `settings/settings.proposal.json`,
  `settings/guard-paths.json`, and `adapters/opencode/opencode.jsonc`, while
  `~/.gemini/config/mcp_config.json` stays readable and write-denied inside `agentbox agy`.
- **Write-deny immutable control paths across `agentbox`, frontend guards, and Kaimon's daemon
  sandbox.** `sandbox/policy.toml`, `sandbox/daemon.toml`, `lib/harness/sandbox.py`,
  `hooks/guard/frontends/omp.py`, and `settings/settings.proposal.json` deny writes to seven
  control files below `~/.gemini/` in `agentbox agy`, `statusline-command.sh` and its `claudex`
  twin in `agentbox claude`, `models.yml` and `mcp.json` in `agentbox omp` and the oh-my-pi guard,
  and `~/Research/.kaimon/tools.json` across the frontends and Kaimon's daemon sandbox (via a new
  `deny_write_files` key in `sandbox/daemon.toml` emitting `(literal …)` in macOS SBPL and
  post-write `--ro-bind-try` in Linux `bwrap` with existing-parent pinning in `sandbox/jobbox`).
- **Absorb 24 public academic hosts into `settings/network.toml` and manage Antigravity URL grants
  through a sidecar manifest.** `settings/network.toml` adds 24 public academic and research hosts
  to `allow` (keeping the five existing subdomain entries alongside their parent domains);
  Antigravity emits `read_url`, `execute_url`, and `download_url` grants for `allow` hosts and
  `read_url` and `download_url` grants without `execute_url` for `fetch` hosts (withholding
  `execute_url` and `download_url` when a portless `deny` covers a descendant); and
  `~/.gemini/config/harness-grants.json` (written after `config.json`) tracks only harness-owned
  rules without adopting pre-existing user grants, so `harness install --apply` prunes removed
  managed grants while keeping all user-added grants.
