- **The guard answers `allow` on a pass for Antigravity's `finish`, as for its other agent tools.**
  A subagent with a structured output ends with this call, which carries only `result` and has no
  "Always Allow" grant in the app. The guard's `ask` prompted on every such end, as `tool:finish`,
  and a prompt that nobody answered timed out, so the subagent returned its result as plain text. A
  denial or ask from any check still wins.
