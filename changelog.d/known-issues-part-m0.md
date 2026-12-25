- **Add `scripts/migrate-known-issues.py` to parse `KNOWN_ISSUES.md` files, sync GitHub labels,
  and migrate issues idempotently.** The script parses all five `KNOWN_ISSUES.md` heading formats
  with CommonMark fence tracking, normalises compound and annotated `kind` fields into the
  canonical `kind:*` labels, enforces `--allowed-owners` (defaulting to `Profile.org`) before
  invoking `gh`, defaults to dry-run without `--apply`, skips already-migrated IDs via `[<ID>]`
  and `Legacy ID: <ID>`, passes issue bodies via `--body-file`, and writes `legacy_id -> #number`
  to `--map-out` on `--apply`.
