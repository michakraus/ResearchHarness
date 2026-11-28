- **`build-part` step 6 sends a new `edges.md` line through a pull request from a worktree.** It
  edited the main checkout `~/Research/Harness` before, which left an uncommitted change that
  blocks `harness update --apply`; `build-reviewed` and the header of `edges.md` point to step 6,
  and a dispatcher that cannot open the pull request puts the line into its report.
