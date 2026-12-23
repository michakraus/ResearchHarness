- **The edge catalogue of `build-part` holds three more classes of a numerical method that rounding
  breaks.** The first is an invariance test on a state cut to a rank between two nearly equal
  weights. The second is an invariant bounded by a multiple of `eps(T)` after steps of an iterative
  implicit solve. Both passed locally and failed on some x86 runners of CI. The third is one
  round-off bound for several components, taken from the largest of them, which hides a variation of
  order 1 in another. The count of the section in `docs/src/agentic/edges.md` is 113.
