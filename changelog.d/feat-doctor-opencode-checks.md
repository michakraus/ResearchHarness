- **`harness doctor` checks OpenCode's own resolution of the installed configuration.** Two lines
  after `OpenCode directory`, `OpenCode config` and `OpenCode agents`, run
  `opencode debug config --standalone` and `opencode debug agents --standalone`: the first fails
  where `opencode.jsonc` holds no permission rule of effect `deny`, the second where a file of the
  agents directory has no agent, or where an agent allows `shell` or `*` after its first `shell`
  deny, which OpenCode's last-match rule lets mask the deny. Both run with OpenCode's data, state
  and cache in a temporary directory that `doctor` removes, so they also run in a session's
  sandbox.
- **`harness doctor`'s `OpenCode` line gives the version in a session's sandbox.** It runs
  `opencode --version` in the same kind of temporary directory; with the default one the sandbox
  refused OpenCode's log, and the line was always a `SKIP` there.
