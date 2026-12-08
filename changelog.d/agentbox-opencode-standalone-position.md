- **`agentbox opencode` puts `--standalone` after a subcommand.** OpenCode 2.0.16 refuses the flag
  before a subcommand (`Unrecognized flag: --standalone in command opencode run`), so every
  `agentbox opencode run …` failed, and with it F1 and F4 of `scripts/probe-agentbox.py`. The
  launcher now puts the flag after the first argument where that argument does not start with
  `-`: a subcommand or a directory, which both take it there. With no argument, or a first one
  that starts with `-`, it stays first. A subcommand without the flag, such as `mcp`, fails with
  OpenCode's own error and so does not reach the background service outside srt.
