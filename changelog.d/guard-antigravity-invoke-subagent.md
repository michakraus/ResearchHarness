- **The guard answers `allow` on a pass for Antigravity's `invoke_subagent`, as for its other agent
  tools.** The call carries only `Prompt`, `Role` and `TypeName` and has no "Always Allow" grant in
  the app, so the guard's `ask` prompted on every subagent start. Each tool call of the subagent
  passes the guard on its own, and the path list still refuses a call that names a denied path.
