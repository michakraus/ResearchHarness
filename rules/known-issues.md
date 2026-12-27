---
paths: ["**/KNOWN_ISSUES.md"]
description: Where known issues live in GitHub code repositories versus prose repositories, their label and citation form, and when an entry comes and goes.
---

# Known issues

Known issues record what is known to be wrong and not fixed, in the present tense. Where they live
depends on the repository kind:

- **GitHub code repositories (`Packages/`, `Experiments/`, `Harness/`):** known issues live on
  **GitHub Issues**. Feature pull requests never create or edit a local `KNOWN_ISSUES.md` file.
- **Prose repositories (`Papers/`, `Books/`, `Projects/`, `Knowledge/`, `Environment/`, `Tasks/`,
  `Library/`, `Formal/`, and `Reports/` — including `Reports/` even when hosted on GitHub):** known
  issues live in a local `KNOWN_ISSUES.md` at the repository root, beside `README.md` and
  `CHANGELOG.md`.

In both kinds of repository, these core rules hold:

- **What goes in:** every finding with evidence that its pull request does not fix. A pure style
  remark that a formatter or a lint check fixes stays out.
- **A defect that the branch causes stays out.** A changelog line that the branch makes false is an
  example. The branch fixes it before its pull request is ready for review. A doubt that a later
  run answers is not a defect either.
- **A limit of a form that the plan decided goes in.** A clause of the part's spec prescribes
  the form, so the branch does not cause the limit. Its `found` field names the clause.
- **A code citation names an anchor, not a line:** the file's path in one code span, a space or a
  line break, then the anchor in the next code span, as in
  `` `hooks/guard/shell.py` `def readings(` ``. The anchor is a literal text that occurs exactly
  once in the file and holds no backtick: a definition, such as `def name(`, `class Name` or a
  constant's assignment, a key of a TOML, JSON or YAML file, or a heading; else a distinctive
  fragment of the cited line. A whole file is cited by its path alone. The form holds in the
  `location` field and in the evidence, so no citation holds a line number or a line range. Tool
  output quoted in a fenced block stays as the tool printed it, line numbers included: it cites
  nothing. A citation of a file outside the repository, such as a file of a released package,
  names its version and keeps its line.

## GitHub code repositories

- **Feature PRs never edit a backlog file.** During a builder-critic loop, non-blocking defects
  (pre-existing defects, `upstream` faults, plan-decided limits, `not verified` doubts that no run
  of the part answers, and `found late` defects outside every clause's domain) go into the pull
  request body under `## Follow-up issues`, never into `KNOWN_ISSUES.md`.
- **The dispatcher files deduplicated GitHub issues once the PR is ready for review**, only in the
  user's own GitHub organisations as the tree instructions list them. In any other repository, ask
  the user first and file nothing until the user approves. Before filing, check existing open issues
  for a duplicate so retried runs do not create duplicate issues.
- **Dedicated follow-up PRs:** every actionable follow-up issue receives its own follow-up pull
  request (`closes #NN`) queued once the triggering PR is ready for review, so issues do not
  accumulate.
- **Label taxonomy:** each GitHub issue carries one `kind:` label matching the seven kinds:
  `kind:defect`, `kind:missing-test`, `kind:dead-code`, `kind:docs`, `kind:upstream`,
  `kind:not-verified`, `kind:found-late`. Migrated historical entries also carry
  `migrated-from-known-issues`, a `[K<n>]` title prefix, and `Legacy ID: K<n>` in the body so
  historical `CHANGELOG.md` references stay searchable.
- **Issue body fields:** each issue names the problem in one present-tense sentence, its `location`
  in the anchor citation form above, its `evidence` (command and output or short reproducer), and
  its `found` source (pull-request number, clause, or date — never a `Tasks/…` path).
- **Scoped context during builds:** `scripts/spec-bundle.py --issues-json <file>` injects only open
  GitHub issues whose cited file path overlaps the part's `Files` or whose `#<number>` is named in
  the spec. A known issue blocks a part only when the part claims to fix it.

## Prose repositories (`KNOWN_ISSUES.md`)

- **No empty file.** The file exists when it has an entry, so it never says "checked, nothing
  found" when nobody checked.
- **One entry per issue**, with a stable ID that is never reused. An existing ID (`A1`, `D7`, …)
  stays, because CHANGELOG entries cite it. A repository with no IDs numbers its entries `K1`,
  `K2`, …. A new entry takes `K<n+1>` in every repository, after the highest `K<n>` that the file
  has ever held. A removed entry keeps its ID, so the highest ID in the file can be lower: take
  the highest from the file's history,
  `git log origin/main -p -- KNOWN_ISSUES.md | grep -oE '^[-+]### K[0-9]+' | grep -oE '[0-9]+' | sort -n | tail -1`.
- **Two entries are one issue only when one fix closes both.** Both entries stay, and the later
  one names the earlier ID in its `found` field. A partial overlap is two issues, and neither entry
  names the other: a fix of one would leave the other pointing at an ID that is gone.
- **The layout:** each entry is a `### <ID> · <problem>` heading with a bullet list of the other
  four fields. A group heading, such as `## Upstream`, stays a `##` heading above its entries, in the same order as the source.

| field | holds |
|:--|:--|
| location | the first place in the code that the text cites, as a code citation (above); else the first path it names; else `—` |
| problem | one sentence, in the present tense; for a longer entry, its bold lead sentence or its `####` heading, word for word |
| evidence | a command and its output, or a short snippet that reproduces it; the rest of a longer entry, word for word; else `—` |
| kind | defect · missing test · dead code · docs · upstream · not verified · found late |
| found | a pull-request number or a date, never a `Tasks/…` path; else the date of the commit that added the lead sentence (`git log -S`); for the later entry of one issue, also the earlier ID |

- **Anchor citations in existing entries:** an entry with a `file:line` citation takes the anchor
  form when it is next edited. When a `KNOWN_ISSUES.md` exists in the harness repository,
  `harness test` fails on an anchor that occurs zero times or more than once, on a cited file that
  git does not track, and on a `file:line` citation of a tracked file, outside fenced blocks.
- **Prose around the entries:** each fact about one entry goes into its `found` field or its
  `problem`. A paragraph that holds a general lesson goes into the pull-request body for the user
  to place, for example in `Knowledge/`. Nothing is dropped in silence.
- **An entry believed fixed on `main`** stays unchanged, with kind `not verified`, and the pull
  request names it. A move verifies nothing.
- **An entry leaves the file when its fix merges**, and the CHANGELOG entry of the fix names its ID.
- **Every agent reads the file before it adds an entry.** A critic reads it too: a known issue
  blocks only when the part claims to fix it.
