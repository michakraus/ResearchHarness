- **Fix eight core library, CLI bootstrap, and worktree hook defects.** `harness repos push` runs
  `git push --porcelain` without a 60 s cutoff, resolves Git's configured push remote instead of
  hardcoding `origin`, parses the destination ref(s) reported by `--porcelain`, and verifies every
  matched destination ref against non-empty `HEAD` via `git ls-remote` (requiring exit status 0 and
  no rejected or deleted status). Non-Claude `[setup]` profiles skip loading `[claude]`
  models when `models.toml` omits `[claude]` (while still validating neutral frontmatter), and
  `harness worktree` falls back to the checkout's `hooks/worktree.py` when a non-Claude frontend
  is installed without `~/.claude/hooks/worktree.py`. `harness update` invokes
  `repo / "bin" / "harness"` with `RESEARCH_HARNESS_INTERPRETER` cleared, and `bin/harness` checks
  the `.harness-sync` stamp against `uv.lock` (preserving `dev` stamps and unstamped `dev`
  environments when re-syncing outside a session). `network.registrable` matches multi-label
  suffixes only at label boundaries, and `network.check_entry` rejects single-label hosts in
  `allow`, `fetch`, and `infrastructure` and non-ASCII port digits. `protection._workflow_triggers`
  reads both unquoted `on` (`True`) and quoted `"on"` keys. Antigravity's `worktree_rule` embeds
  `install.python_interpreter()` when `RESEARCH_HARNESS_PYTHON` is set. `hooks/worktree.py` refuses
  empty or whitespace-only `worktree_path` values before resolving paths and treats unreadable
  `.git` files in `record_of` as `orphan` rather than aborting sweeps. `hooks/worktree_manifest.py`
  computes `=X.Y` and `=X` compat bounds as single-version ranges (`bump(v, PATCH)`), verifies
  manifest string UUIDs case-insensitively against `Project.toml` `[deps]`, and warns cleanly on
  malformed TOML field types.
