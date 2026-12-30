- Add `lib/harness/policy.py` and `tests/harness/policy.py` as the canonical typed policy and
  cross-frontend invariant verifier for secret read-denies, immutable control-path write-denies,
  and Antigravity URL grant compilation across Claude Code, OpenCode, oh-my-pi, Antigravity,
  macOS/Linux `srt` sandboxes, and Kaimon's `jobsandbox`.
- Close six cross-frontend secret read-deny gaps (`~/.config/anthropic/credentials`,
  `~/.gemini/jetski-standalone-oauth-token`, `~/.config/claudex/.claude.json`,
  `~/.gemini/config/mcp_config.json`, `~/.cache/gh`, and `~/.cache/kaimon/sessions.json`) across
  `settings/settings.proposal.json`, `settings/guard-paths.json`, and
  `adapters/opencode/opencode.jsonc`, while keeping `~/.gemini/config/mcp_config.json` readable and
  write-denied inside `agentbox agy`.
- Add immutable control-path write-denies for `agentbox agy` (seven control files below
  `~/.gemini/`), `agentbox claude` (`statusline-command.sh` and its `claudex` twin), `agentbox
  omp` (`models.yml` and `mcp.json`, also protected in `hooks/guard/frontends/omp.py`), and
  `~/Research/.kaimon/tools.json` across `sandbox/policy.toml`, `sandbox/daemon.toml`,
  `lib/harness/sandbox.py`, and `settings/settings.proposal.json`.
- Absorb 24 public academic and research hosts into `settings/network.toml` `allow` (retaining the
  five existing subdomain entries alongside their parent domains), emit `read_url`, `execute_url`,
  and `download_url` grants for Antigravity `allow` hosts and `read_url` and `download_url` grants
  without `execute_url` for `fetch` hosts, and track harness-managed Antigravity grants in
  `~/.gemini/config/harness-grants.json` so `harness install --apply` prunes removed managed grants
  while preserving all user-added grants.
