- **`build-part`'s edges add a relative stop against an inflated start residual.** A solve that
  stops on `f_reltol` relative to a predictor residual can return `SUCCESS` far from the solution
  at a large state scale, so a numerical part's spec now decides which stop a `SUCCESS` must meet,
  and the part tests a scale where only the relative stop holds. The docs page on edges counts 70
  entries for a numerical method.
