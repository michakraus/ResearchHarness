- **The skill `julia-structure` is gone; its content is a reference section of the docs.** Two
  controlled trials, 44 sub-agent runs over four question classes (definition counts, dispatch,
  callers, methods that `@eval` builds), measured no effect of the skill on accuracy, and it
  changed the route of one run in 24: a session loads the package or reads the text without it.
  A skill costs context in every session's listing, so it goes. The section "Structural questions
  about Julia code" of the page Scripts keeps what a reader needs: which tool answers which
  question, what each tool is blind to, and why an empty result is unknown. `julia-builder` and
  `julia-pr-reviewer` no longer preload the skill, `rules/julia-code.md` points at the section,
  and the install, the settings proposal, the OpenCode permissions and the skill-trigger queries
  drop it. `harness install` reports each installed copy as `EXTRA` and leaves it; remove those
  by hand.
