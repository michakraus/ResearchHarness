- **The code-quality rules that only Claude Code's memory held reach every frontend.**
  `rules/julia-tests.md` states that a seeded draw is untyped and rounds on assignment, that no
  test passes or fails on wall-clock time, that a training outcome is a script and not a test, and
  that no check pins an exact floating-point value. `rules/julia-code.md` states that every struct
  field is concretely typed through a type parameter, with the `eltype(ST)` trap. `julia-critic`
  and `julia-pr-reviewer` judge these as defects, and the three critics treat a removed exact pin
  as no defect.
- **Contradictions between instruction layers are settled.** `instructions/core.md` fixes a small
  pre-existing bug next to the diff in the same change, and sends a larger one to
  `KNOWN_ISSUES.md` or its own PR. `rules/instruction-files.md` asks for precise, professional
  English with the discipline of ASD-STE100. `rules/generated-hooks-and-workflows.md` sends a hook
  or workflow change through a `changelog.d/` fragment and a pull request.
- **The Antigravity budget case counts what Antigravity loads always**: the global file and the
  always-on rules, as the install's own check does. It counted the glob rules too, which load only
  for a matching file, and so reported 462 bytes of headroom where the always-on set has more.
