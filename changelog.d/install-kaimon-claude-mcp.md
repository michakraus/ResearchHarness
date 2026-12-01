- **`harness install` sets the Kaimon server in Claude Code's `~/.claude.json` and in
  `~/.config/claudex/.claude.json`.** Before, no step of the harness gave Claude Code its Kaimon
  entry, so a new machine had no Kaimon tools until someone ran `claude mcp add` by hand, once for
  each configuration directory. The entry carries the token of `~/.config/kaimon/auth-token` as its
  bearer, as the Antigravity entry does, so it also connects under `agentbox` on macOS; after a
  new token, run the install again. A missing `.claude.json` or token file is a warning, and a
  `.claude.json` that cannot be merged is a `REFUSED` line. K225 records the macOS directory
  `/opt/homebrew/bin` in the PATH of the systemd units, and K227 that on Linux no frontend under
  `agentbox` reaches Kaimon, as srt gives it a network namespace of its own.
