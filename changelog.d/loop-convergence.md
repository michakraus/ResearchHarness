- **The dispatcher of `build-part` runs `gate.jl --named <list> --no-sweep` beside each critic
  round of a Julia part.** The gate's exit status is the verdict on the named mutants, in place of
  the builder's *Mutants* table, and a failed step goes to the fix builder as a blocking defect.
  The builder writes its named mutants to `named.toml` in its scratch directory, where the gate
  finds them.
- **The verifier of the repository runs before the round-1 critics of a `build` part, not only
  at the finish.** The dispatcher commits its fixes and sends the builder each finding that it
  leaves. A quarter of the `build` input of 2026-11-22 to 2026-12-06 went into rounds after a
  PASS, and several of their defects dated from the first design.
- **A fix-round builder re-runs the reproducers of every earlier critic round and runs the
  mutants of its fix diff before it returns.** `julia-builder`, `python-builder` and
  `part-builder` list both, in *Mutants* and in a new *Reproducers* table, and the dispatcher
  passes the reproducer directories of every earlier round. A fix that brings back an earlier
  defect fails in the builder's round, not in the next critic's.
- **A ruling of the arbitrator or a decision of the advisor that prescribes a formula or a
  scaling names a probe that runs it at the extremes of its domain.** It extends the rule that a
  ruling which adds a branch names the test that catches the branch's removal. Three of the ten
  fix regressions of the audit of 2026-12-06 came from fixes that an arbitrator prescribed.
- **`edges.md` opens with two classes that every part whose code takes numbers decides at plan
  time.** They are element types that are not concrete (an abstract `T`, `Integer`, `Bool`), and
  non-finite, empty or extreme-scale inputs, with overflow in products and norms. `plan-parts`
  names them for *Decided at the edges*. Six loops of the audit came from edges decided late, most
  of them in these two classes.
