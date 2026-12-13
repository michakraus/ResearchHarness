- **The guard answers `allow` on a pass for Antigravity's agent tools `send_message`, `schedule`,
  `manage_task` and `manage_subagents`, as for its progress-display tools.** These tools carry no
  path, command or network request and have no "Always Allow" grant in the app, so the guard's
  `ask` prompted on every call, such as `Allow running send_message?`. A denial or ask from any
  check still wins.
