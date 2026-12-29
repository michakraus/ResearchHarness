- **Fix eight edge-case defects across shell shims, scripts, workflows, and the dotfiles absorb
  helper.**
  `sandbox/shims/ps` rejects `0` and all-zero digit strings via `refuse()` (exit 2) instead of
  signalling the process group with `kill -0 0`. `adapters/claude/statusline-command.sh` reads its
  seven `jq` fields one per line via `IFS= read -r` (sanitising embedded newlines) and pins
  `LC_ALL=C` so empty rate limits never shift later fields and fractional percentages and token
  counts format consistently under non-C locales. `launchagents/claude-autocommit` refuses `"C"`
  copy porcelain records alongside `"R"` rename records so source paths are never misparsed as
  separate status entries. `githooks/workflows/Downgrade.yml` and `githooks/workflows/CI.yml` keep
  their `groups` jobs in parity by emitting `[{"group": ..., "args": ...}]` matrix rows so
  `Downgrade.yml` passes explicit group names in `test_args` when `split = false` rather than empty
  arguments. `scripts/audit/crosscheck.sh` guards the final `printf` on `${#failed[@]} -gt 0` so
  macOS `/bin/bash` 3.2 under `set -u` exits 0 when no file failed. `scripts/parts-table.awk`
  parses `## Parts` and `### File collisions` rows and separator lines both with and without a
  trailing `|`. `scripts/session-tokens.py` exits 0 on empty project trees and zero
  call/cost/carried totals (reporting `0.0%` share when `total_carried` is zero) and checks
  `"subagents"` in path components relative to `~/.claude/projects` instead of substring matching.
  `examples/dotfiles/dot_local/bin/executable_dotfiles-absorb.tmpl` fails
  `unchanged_in_source` on failed `chezmoi`/`sha256` pipelines or an empty `written` hash so empty
  outputs never compare equal as unchanged.
