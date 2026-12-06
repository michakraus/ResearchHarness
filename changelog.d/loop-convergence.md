- **The dispatcher of `build-part` runs `gate.jl --named <list> --no-sweep` beside each critic
  round of a Julia part.** The gate's exit status is the verdict on the named mutants, in place of
  the builder's *Mutants* table, and a failed step goes to the fix builder as a blocking defect.
  The builder writes its named mutants to `named.toml` in its scratch directory, where the gate
  finds them.
