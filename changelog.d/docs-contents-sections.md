- **Each instruction file of more than 100 lines opens with a contents list.** The global
  `CLAUDE.md`, the rules `instruction-files.md` and `julia-code.md`, 15 agents and three skill
  pages gain a `**Contents**` block of links to their `##` headings, in the form of
  `julia-release` and `build-part`, so a reader jumps to a section instead of scrolling. The line
  references of `docs/figures/` and `KNOWN_ISSUES.md` into those files follow the shift. The three
  frontend deltas stay without one, because a block takes each over the 5,632-byte budget of a
  delta, and so does `instructions/core.md`, because a block takes the instruction files and rules
  that Antigravity installs over their 80,000-byte budget. `rules/julia-tests.md` and
  `KNOWN_ISSUES.md` have no `##` headings to list.
