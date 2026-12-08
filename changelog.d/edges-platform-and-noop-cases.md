- **`edges.md` names two new defect classes for a part that predicts what another tool does.** A
  sandbox profile checked against the rules of one platform only: srt gives a write path read on
  Linux but not on macOS, so a split of the read paths that held on Linux left a write path
  unreadable on macOS. And a no-op case whose input already holds what the change adds, so a
  mutant that adds the item wherever it is missing passes. The docs page on edges counts 57
  entries for a part that predicts what another tool reads or does.
