- **Antigravity makes a worktree and merges in one with no prompt.** The guard lifted the worktree
  hook line `/usr/bin/env -i [-C <repo>] … worktree.py add|remove <word>` out of the sandbox, but
  no grant matched it, so the app asked the user for each worktree; the adapter now renders one
  `command(regex:…)` allow rule for exactly that line, and a probe case holds the rule to the
  lines that the guard lifts. The rm check read `git -C <worktree> merge …`, the only form in which
  Antigravity lifts a git in another directory, as a merge aimed at another repository and asked; it now reads each `-C` as a
  `cd`, so a merge or a `git rm` in a worktree passes in either form, in every frontend.
