- **The dispatcher of `build-part` runs `gate.jl --named <list> --no-sweep` beside each critic
  round of a Julia part.** The gate's exit status is the verdict on the named mutants, in place of
  the builder's *Mutants* table, and a failed step goes to the fix builder as a blocking defect.
  The builder writes its named mutants to `named.toml` in its scratch directory, where the gate
  finds them.
- **The verifier of the repository runs before the round-1 critics of a `build` part, not only
  at the finish.** The dispatcher commits its fixes and sends the builder each finding that it
  leaves. A quarter of the `build` input of 2026-11-22 to 2026-12-06 went into rounds after a
  PASS, and several of their defects dated from the first design.
