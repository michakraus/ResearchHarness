- **`harness install` warns about a key of `[model_overrides]`, `[variants]` or
  `[reasoning_effort]` in `models.toml` that names neither an agent nor a council seat.** OpenCode
  and oh-my-pi each print the warning for their own merged tables. Such a key, for example one
  left behind when a council seat is renamed, was ignored without a word.
