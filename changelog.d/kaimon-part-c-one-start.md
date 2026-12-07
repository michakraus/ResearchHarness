- **A loop agent starts at most one Kaimon session per round, and probes in fresh processes after
  the first failure answer.** A `ping` or a `start_session` that times out, a call that answers
  "stalled", "disconnected", "No session matched" or `CONNECT_TIMEOUT`, or Kaimon not connected
  ends the session's use for the round, with no second start and no restart. Two critics that
  waited for a second timeout of `start_session` ran for 471 and 91 minutes before they probed in
  fresh processes.
- **Code that loads `PythonCall`, `SymPyPythonCall` or `CondaPkg` stays out of the Kaimon
  session**, because it ends the shared process; such a probe runs in a fresh process.
- **The reports of `julia-builder` and `julia-critic` hold a `Kaimon:` line** after
  `Spec bundle:`: `warm`, `cold` with the answer that ended the session, or `not used`.
- **The guard's refusal of a dead Kaimon key gives both rules**: one start per round for a loop
  agent, from `skills/build-part/evidence.md`, and the rule of two start timeouts for any other
  session, from `instructions/core.md`.
