- **The worktree broker's profile lists its staging directory among its read paths.** srt on
  macOS reads below a denied path only on the read paths, and gives a write path write but not
  read, so after the split of `~/.local` the boxed `git worktree add` of a create under `agentbox`
  on macOS wrote the worktree's `.git` file and failed with `fatal: not a git repository`. The
  split of each read path above the staging directory now lists the staging directory itself in
  its sorted place. srt on Linux skips a read path at or below a write path, so the entry binds
  nothing read-only there.
