- **On Linux, every frontend under `agentbox` reaches Kaimon (K227).** srt runs the frontend in a
  network namespace of its own, where nothing listened on `127.0.0.1:2828`. On Linux `agentbox`
  now starts a `socat` relay on that address inside the namespace, which reaches Kaimon through
  srt's proxy with the token of `HTTP_PROXY`, and every frontend's network list holds
  `127.0.0.1:2828`. The frontends keep the address `http://127.0.0.1:2828/` and their bearer.
  K228 records that the worktree hook cannot reach the broker under `agentbox` on Linux, as srt's
  seccomp filter refuses a new Unix socket, and K229 that no probe checks the reach of Kaimon on
  Linux.
