- **`harness install` skips an empty settings file in its scan for permission rules outside
  `~/.claude/settings.json`.** On Linux, Claude Code's sandbox puts an empty read-only file at a
  missing `.claude/settings.json` or `.claude/settings.local.json` that it protects while a
  sandboxed command runs, so an install beside a running session warned that each placeholder
  "cannot be read as a settings file". An empty file holds no rule; a file that is not empty and
  not JSON is still a warning.
