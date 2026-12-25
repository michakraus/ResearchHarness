- **Sectioned `changelog.d/` fragments, `Changelog: none` parity, and direct `CHANGELOG.md` edit
  enforcement.** `harness changelog` accepts `--root` and `--heading`, matches package unreleased
  headings (`## [Unreleased]` and `## [Unreleased] — targeting X.Y.Z`), groups `.breaking.md`,
  `.feature.md`, `.fix.md`, and `.changed.md` fragments into canonical Keep-a-Changelog subsections
  (normalising `.fix.md` under `### Fixes` when `CHANGELOG.md` already uses that heading and
  merging without duplicate subsections), and honours `Changelog: none` commit trailers in
  `--check BASE`. `githooks/check.jl` refuses direct `CHANGELOG.md` edits in repositories that hold
  `changelog.d/` except on release commits (version bump and deleted fragments) or rollup commits
  (deleted fragments with no `src/` or `ext/` change), and requires recognised section suffixes for
  fragments when `Project.toml` names a package. `githooks/release-notes.jl` refuses to build
  release notes when any `changelog.d/*.md` fragment other than `README.md` remains un-folded.
