- **`edges.md` names a source change whose old meaning a docs test asserts.** Where a diff changes
  a function that a docs generator or a test under `docs/` calls, a builder runs the docs build,
  its tests included, on the head before the critic, so a green suite cannot hide a red docs run.
