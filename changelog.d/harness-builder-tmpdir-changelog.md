- **A builder writes its scratch files below `$TMPDIR/builder/<worktree name>/`, and edits
  `CHANGELOG.md` itself.** The Write tool of a worktree-isolated agent refuses a path below
  `~/Research/.scratch/` outside its worktree and accepts `$TMPDIR`, so the first builder of a part
  could not write its mutant lists or its pull-request body to `~/Research/.scratch/builder/`.
  `julia-builder`, `python-builder`, `part-builder`, `build-part` and `evidence.md` name the new
  directory; `evidence.md` tells the builder to read `$TMPDIR` once with `printf`, write absolute
  paths, and stop when `$TMPDIR` is empty. The critic's directory stays
  `~/Research/.scratch/critic/`. `julia-surgical-fix` no longer forbids an edit of `CHANGELOG.md`,
  which `julia-builder` asks for, and both branch verifiers and `julia-pr-shepherd` name
  `changelog-scribe` as the agent that drafts an entry, not as the owner of the file. A case of
  `harness test script_cases` reports each file below `agents/`, `skills/` and `instructions/`
  that names `.scratch/builder/` or calls `changelog-scribe` the owner of `CHANGELOG.md` with a
  "which owns" clause.
