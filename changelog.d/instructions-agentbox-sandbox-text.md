- **OpenCode and oh-my-pi are told which sandbox holds them.** Their deltas said "There is no
  sandbox" and that the network lists apply to Claude Code only, which is false under `agentbox`:
  an OpenCode session under it refused a harmless probe because "this environment has no sandbox".
  `OPENCODE-DELTA.md` and `OMP-DELTA.md` now say that under `agentbox` (`AGENTBOX=1`) srt holds the
  frontend and reaches only the hosts of `network.toml`, and on Linux hides the credential files and
  masks the keys and tokens, and that without `agentbox` there is no sandbox. The line of each
  sub-agent with a shell says that Claude Code's sandbox does not hold the session, and points to
  the global `AGENTS.md`.
