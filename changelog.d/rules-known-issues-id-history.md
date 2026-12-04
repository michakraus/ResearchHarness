- **A new known-issues ID follows the highest ID that `KNOWN_ISSUES.md` has ever held.** The rule
  said "the highest `K<n>` in the file", so the ID of a removed last entry went to the next new
  entry, and two CHANGELOG lines then named one ID for two issues. The rule gives the
  `git log -p` command that finds the highest ID in the file's history.
