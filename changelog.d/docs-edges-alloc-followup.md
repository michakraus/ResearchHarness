- **The edge catalogue of `build-part` holds four more classes of allocation-check migrations.**
  The additions cover stateful solvers and integrators measured across repeated warm calls without
  resetting mutable state, unescaped probe or mutant allocations that Julia 1.13 escape analysis or
  dead-code elimination removes, minimum-of-`n` helper unit tests that never make the final reading
  the sole clean call, and census-based test migrations whose counts drift after concurrent merges
  on `origin/main`. The count of the section in `docs/src/agentic/edges.md` is 98.
