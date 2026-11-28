- **`build-part` step 6 sends a new `edges.md` line through a pull request from a worktree.** It
  edited the main checkout `~/Research/Harness` before, which left an uncommitted change that
  blocks `harness update --apply`; `build-reviewed`, the header of `edges.md` and the manual's
  *Edges* and *Skills* pages follow step 6, and a dispatcher that cannot open the pull request
  puts the line into its report.
