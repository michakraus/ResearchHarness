- **Antigravity's guard answers `allow` for `update_focus` and `update_steps` when every check
  passes.** Both tools only update the live progress display and have no "Always Allow" grant in the
  app, so answering `ask` prompted the user on every call even in Auto mode. A denial or ask from
  any check still wins, and every tool outside the guard's allow list keeps `ask` so Antigravity's
  own permission policy decides.
