- **The Kaimon check accepts a live session in another PID namespace.** Under `agentbox` on Linux
  the guard runs in srt's PID namespace, and `os.kill` on a gate's `pid` found no process, so the
  check refused the key of every live session. When the gate file's `machine` names a PID namespace
  that is not the guard's own, the check now takes the session as live while its file changed within
  the last 60 seconds; Kaimon writes the file again at each pong, every 5 seconds. A gate in the
  guard's own namespace keeps the `pid` test.
