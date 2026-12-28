- **Nine conflicting instruction passages now hold one rule.** `rules/julia-docs.md` leaves the
  docs build of `julia-builder` to the pull request's Documentation workflow while other sessions
  run it; `rules/julia-code.md` scopes abstract-field fixes to the structs that the change touches
  and lists the others in the report; `skills/julia-surgical-fix/SKILL.md` scopes its limits and
  `git switch` ban to fixing a finding so an agent with a part or branch follows its own
  definition; `skills/julia-performance/SKILL.md` bars comparing two `@allocated` readings with
  `==` while permitting a minimum of warm readings to be compared with 0;
  `skills/julia-release/SKILL.md` marks `git reset --hard origin/master` as a user command;
  `skills/build-part/SKILL.md` sets `model: large` and removes the sonnet dispatcher paragraph;
  `agents/julia-pr-shepherd.md` and `adapters/claude/CLAUDE.md` align on `cacheTtl: 1h` while the
  shepherd still waits for no CI run; `hooks/context-handoff.py` directs a dispatching session to
  start a new session without asking and a single-task session to finish in place; and
  `adapters/antigravity/UNDER-ANTIGRAVITY.md` adds a `git` section injected by
  `adapters/antigravity/adapter.py` into every agent with the `shell` tool.
- **Suite coverage for the unified rules and hand-off text.** `lib/harness/script_cases.py` adds
  `one_rule(read)` and its controls, `hooks/probe.py` checks the full hand-off text of
  `context-handoff.py`, and `adapters/antigravity/adapter.py` tests the `git` section and updates
  its fixtures (`julia-builder`, `julia-critic` and `reader`).
