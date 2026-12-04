- **`dispatch-delta.jl --api` no longer counts a constructor on a type variable of an internal
  type as API (K255).** For `(::Type{<:A})(x)` or `(::Type{T})(x) where T<:A`, `generic_module`
  now gives the module of the bound `A`, not `Core`, and `public_generic` reads the bound too: the
  method is API where `A` is a public name, and a change to it on an internal type no longer gives
  a `FAIL: removed method`. A type variable bounded by `Any` or by a union still names `Core`.
