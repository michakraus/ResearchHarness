- **`harness setup` installs ripgrep on Linux, and `harness doctor` checks `rg`.** `srt`, the
  sandbox that `agentbox` starts, stops with `Sandbox dependencies not available: ripgrep (rg) not
  found` without an `rg` program on the `PATH`. The shell function `rg` that Claude Code defines
  is no such program, so a host with Claude Code alone had none.
