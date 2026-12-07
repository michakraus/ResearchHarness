- **The worktree broker drops its Unix-socket route; the hook reaches it over TCP alone.**
  `agentbox` starts the broker with `--listen`, so `worktree.py --serve` and the hook's socket
  client served nobody, and every frontend's srt settings let the box connect to the broker's
  directory, where no broker listened. `worktree.py --serve` now exits 1 with the usage line, an
  `AGENTBOX_BROKER` that is a path exits 1 with one line that names the variable and opens no
  connection, and the rendered srt settings hold no `network.allowUnixSockets`. The check that no
  frontend's `allowWrite` reaches the broker's directory, and the template's none reaches
  `~/.local/state`, stays, as `broker_directory_cases`. With the socket route gone, the hook needs
  no Unix socket inside the box, and K228 leaves `KNOWN_ISSUES.md`. The broker's cases in
  `harness test probe:payloads` run over TCP, so a create and a remove through a real broker now
  run in a session's sandbox on Linux too, where the socket cases were skipped.
