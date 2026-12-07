- **`main` passes `harness test` and `ruff check` again.** Two cases of the `setup` part still
  expected the component list without `lean`: the interactive case picks `rtk` as the third
  component, and the Linux PATH line holds `.elan/bin`. The spec-gate and spec-bundle cases of
  `script_cases.py` move into a function of their own, so `selftest` is below the statement limit
  of `PLR0915` after the cases of two branches met in it.
