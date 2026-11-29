- **`harness install` sets the Kaimon server in Claude Code's `~/.claude.json` and in
  `~/.config/claudex/.claude.json`.** Before, no step of the harness gave Claude Code its Kaimon
  entry, so a new machine had no Kaimon tools until someone ran `claude mcp add` by hand, once for
  each configuration directory. The entry's `headersHelper` reads `~/.config/kaimon/auth-token` at
  each connection, so neither file holds the token. A missing `.claude.json` is a warning, and one
  that cannot be merged is a `REFUSED` line; the setup reference describes the entry and its check.
  K225 records the macOS directory `/opt/homebrew/bin` in the PATH of the systemd units.
