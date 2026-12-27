- **The part `githooks` of `harness test` takes less than half the time where `julia` is on the
  PATH.** In CI it ran close to its limit of 300 s, and a slow runner stopped it with no wrong case.
  Its doctest runs load the standard libraries from Julia's own caches, and its runs of
  `verify-workflows.jl` compile without optimisation. The cases and the limit are the same.
