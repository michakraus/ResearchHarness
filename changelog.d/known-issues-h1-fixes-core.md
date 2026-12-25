- **Core Python, OpenCode adapter, and agentbox probe fixes (K73, K80, K97, K142, K146, K152, K170, K189).**
  `adapters/opencode/opencode.jsonc` drops the stale citation to a private task file (K73).
  `adapters/opencode/UNDER-OPENCODE.md` and its expected fixtures now use the number-neutral
  phrasing "Claude Code preloads an agent's skills; OpenCode does not." so single-skill agents read
  naturally (K97). `expand_home` in `lib/harness/profile.py` refuses an empty `HOME` with a
  `HarnessError` instead of resolving to `/` through `Path.home()` (K80). `install_tree` in
  `lib/harness/setup.py` cleans old versions with `remove_others` so stray files (such as
  `.DS_Store`) and symlinks do not fail the install after linking (K142). `unchosen` in
  `lib/harness/doctor.py` includes `~/.config/claudex/settings.json` in the Claude Code layer check
  so a leftover claudex settings file emits a WARN (K170). `harness worktree --help` in
  `lib/harness/worktree.py` now says "no WorktreeCreate event" to match the module docstring and
  frontend deltas (K189). In `scripts/probe-agentbox.py`, `ask_row` computes `expected` from
  `ask.holds` before handling timeouts so `holds=False` timeouts report `lacks <word>` (K146), and
  `error_head(out, err="")` splits stdout and stderr separately so a leading `error:` line on stderr
  is not glued onto stdout when stdout lacks a trailing newline (K152).
