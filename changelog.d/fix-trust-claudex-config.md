- **`harness trust` checks and writes claudex's `~/.config/claudex/.claude.json` as well as
  `~/.claude.json`.** claudex runs Claude Code with `CLAUDE_CONFIG_DIR=~/.config/claudex`, where
  Claude Code keeps workspace trust, so `harness trust` printed `0 untrusted` while every
  repository raised a trust dialog in claudex. Each untrusted line names its file; a missing
  claudex file is skipped.
