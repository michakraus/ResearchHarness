- **`skills/build-part/edges.md` adds six numerical edge classes from a spline-MHD plan.** Three
  cover precision and forwarding: unpromoted coordinate or derivative-order wrappers, `Float32` SPD
  sums cast for CHOLMOD, and `float(V)` integer inputs into `BigFloat` outputs. Three cover
  discretisation and test design: zero-mean gauge ratios on cancellation noise, square or
  one-coordinate affine-map tests, and Gibbs undershoot in `L²` B-spline projections. `plan-parts`
  and round-1 critics read this catalogue, so future numerical parts decide these edges before the
  build.
