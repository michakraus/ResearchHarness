- **`skills/build-part/edges.md` adds six numerical edge classes from a metriplectic MHD plan.**
  The new entries cover cancelling squared scales between mobilities and affinities, keeping
  `(mantissa, exponent)` dual intermediates out of plain floats, exponent-balanced `ldexp` splits
  for scaled products, validating computed committed arrays before buffer writes, centring
  high-contrast congruent PCG scaling around `1`, and scaling multi-term inner-product invariant
  checks per pair. `plan-parts` and round-1 critics read this catalogue, so future numerical parts
  decide these edges before the build.
