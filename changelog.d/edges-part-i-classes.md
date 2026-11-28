- **`skills/build-part/edges.md` lists four classes from a part on particle-remapping examples,
  under *A numerical method*.** A rejection sampler whose acceptance region a parameter can empty
  never returns, so a guard after the draw is never reached; a guard computed from a quadrature on a
  fixed number of cells refuses inputs at the large end of its range; `Int(T/Δt)` throws an
  `InexactError` in place of the part's `ArgumentError`; and a relative measure whose scale is a
  total of the input is `Inf` when that total is zero. The count of the section in
  `docs/src/agentic/edges.md` is 64.
