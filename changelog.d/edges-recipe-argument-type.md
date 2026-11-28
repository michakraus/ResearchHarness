- **`skills/build-part/edges.md` lists a positional argument of a Makie recipe that the caller
  replaces with a value of another concrete type, under *A type or an interface*.** Makie 0.24
  stores each argument with its concrete type, so such a replacement throws a `MethodError` from
  `ComputePipeline` while a value of the same type recomputes. The entry asks the spec to decide
  the edge and the tests to try both replacements. The docs page on edges counts 39 entries for a
  type or an interface.
