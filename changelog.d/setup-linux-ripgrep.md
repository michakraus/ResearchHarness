- **`harness setup` installs ripgrep on Linux, and `harness doctor` checks `rg`.** `srt`, the
  sandbox that `agentbox` starts, stops with `Sandbox dependencies not available: ripgrep (rg) not
  found` without an `rg` program on the `PATH`. The shell function `rg` that Claude Code defines
  is no such program, so a host with Claude Code alone had none.
- **`harness setup` creates RTK's trust store on Linux when it is missing.** The settings template
  denies writes to `~/.local/share/rtk/trusted_filters.json`. Without that file, `srt` puts a
  mount point there that `bwrap` cannot create, and `agentbox` stops with `Can't create file at
  …/trusted_filters.json: Read-only file system`. The new store trusts no filter, as a missing one
  does, and RTK reads it without a warning, which it prints for an empty file. `harness doctor`
  reports a missing store, so a host that was set up before can see it.
