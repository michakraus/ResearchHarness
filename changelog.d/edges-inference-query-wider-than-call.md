- **`skills/build-part/edges.md` names an inference query whose signature is wider than the
  argument type of a call as an edge class.** From Julia 1.14 a call passes `Float64` with the
  argument type `Core.TypeEgal{Float64}`, so `Base.return_types` with `Type{T}` can give `Any`
  while `@inferred` passes; the remedy queries with `Core.Typeof(T)`. The docs page on edges counts
  42 entries for a type or an interface.
