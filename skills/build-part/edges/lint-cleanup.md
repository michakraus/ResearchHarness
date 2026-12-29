# A lint cleanup

Short triggers for round-1 probing and planning. Search `lint-cleanup-evidence.md` by ID for full
mechanisms and remedies.

- [LC-01] Deleting unused binding leaves its sole upstream computation dead
- [LC-02] Near-identical family outside `Files` glob misses cleanup while changelog claims all went
- [LC-03] Keeping statement behind removed diagnostic guard (`show_status && @warn`)
- [LC-04] New lines in module covered by generated ruff/basedpyright suppression record
- [LC-05] Added `# noqa` hides lint finding unless checked with `--ignore-noqa`
