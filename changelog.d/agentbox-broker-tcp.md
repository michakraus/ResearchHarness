- **`agentbox` starts the worktree broker in its TCP mode and runs srt with the broker's settings
  file.** srt's seccomp filter on Linux refuses a new Unix socket inside the box, so the hook
  could not reach the broker's socket (K228). `agentbox` now starts `worktree.py --listen
  <dir>/<pid>` in place of `--serve`, waits at most 5 seconds for the address file `<pid>.addr`,
  checks its line `127.0.0.1:<port> <token>`, and exports `AGENTBOX_BROKER` as the address,
  `AGENTBOX_BROKER_TOKEN` as the token and `AGENTBOX_SETTINGS` as `<pid>-box.json`, the
  frontend's settings with the broker's port in its network list. srt runs with
  `AGENTBOX_SETTINGS`, so its proxy lets the box reach the broker. Where the broker gives no such
  line, `agentbox` exports neither broker variable, not even the caller's, runs srt with the
  frontend's own settings file, writes one line on stderr, and starts the frontend all the same.
  The launcher's cases in `harness test sandbox` no longer bind a socket, so they all run in a
  session's sandbox on Linux too, where they were skipped; with the skip, `lib/harness/sandbox.py`
  drops its copy of `unix_bind` and `bind_verdict`, which `hooks/probe.py` keeps (K174).
