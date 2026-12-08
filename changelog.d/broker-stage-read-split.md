- **The worktree broker's profile reads no path above its staging directory.** srt on Linux binds
  each read path read-only over the write paths below it (K230), so `~/.local` in the frontend's
  `filesystem.allowRead` made the staging directory below it read-only, and the boxed `git
  worktree add` of a create under `agentbox` on Linux failed with `Read-only file system`. The broker
  now replaces each such read path, in its place, by the entries of its directory off the staging
  path, sorted by name, down to the staging directory's parent, and refuses an `allowRead` that is
  no list of strings. K230 stays open for the frontends' own write paths below `~/.local`,
  `~/.cache` and `~/.config`.
