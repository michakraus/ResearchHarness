- **Kaimon makes a slow `ex` call a background job after 150 s, below Antigravity's MCP deadline.**
  Antigravity ends an MCP tool call after 180 s with no result and no job id. With a promote time
  of 240 s, every `ex` call that ran between 180 s and 240 s failed in Antigravity: 704 of its 723
  Kaimon timeouts from 2026-11-07 to 2026-12-05. `KAIMON_GATE_PROMOTE_AFTER` is now 150 in
  `kaimon.plist` and `kaimon.service`; the docs, `ANTIGRAVITY-DELTA.md` and the `build-part`
  evidence page state the new value, and a case of the Antigravity adapter keeps it below 180 s.
