- **Allow `CLAUDE_CODE_ENTRYPOINT=claude-desktop-3p` in the Claude Code launcher check.**
  In Developer Mode with an API key, the Code tab of the Claude desktop app sets
  `CLAUDE_CODE_ENTRYPOINT` to `claude-desktop-3p` rather than `claude-desktop`. `hooks/guard/launcher.py`
  now accepts both exact values while still requiring `sandbox.enabled: true` in
  `~/.claude/settings.json`, `scripts/audit/report.jl` counts `main:claude-desktop-3p` dispatcher
  sessions alongside `main:claude-desktop`, and `hooks/probe.py` covers both positive and negative
  cases for the new entrypoint.
