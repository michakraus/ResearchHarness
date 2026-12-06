- **The code-quality rules that only Claude Code's memory held reach every frontend.**
  `rules/julia-tests.md` states that no test passes or fails on wall-clock time, that a training
  outcome is a script and not a test, and that no check pins an exact floating-point value.
  `rules/julia-code.md` states that a seeded draw, in `src/` and in a test, is untyped and rounds
  on assignment, and that every struct field is concretely typed through a type parameter, with
  `concrete-fields.jl` as the check and the `eltype(ST)` trap. `julia-critic`
  and `julia-pr-reviewer` judge these as defects, and the three critics treat a removed exact pin
  as no defect.
- **Contradictions between instruction layers are settled.** `instructions/core.md` fixes a small
  pre-existing bug next to the diff in the same change, and sends a larger one to
  `KNOWN_ISSUES.md` or its own PR; an agent whose definition sets a narrower scope keeps it, so a
  loop builder records each pre-existing defect and a branch verifier reports it. The
  `julia-surgical-fix` skill, its docs page and
  `julia-pr-reviewer` state the same exception. `rules/instruction-files.md` asks for precise, professional
  English with the discipline of ASD-STE100. `rules/generated-hooks-and-workflows.md` sends a hook
  or workflow change through a `changelog.d/` fragment and a pull request.
- **The Antigravity budget case counts what Antigravity loads always**: the global file and the
  always-on rules, as the install's own check does. It counted the glob rules too, which load only
  for a matching file, so the rules of this change took its sum past the budget while the
  always-on set stays far below it.
