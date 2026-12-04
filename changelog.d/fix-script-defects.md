- **`dispatch-delta.jl --api` no longer counts the field constructor of an internal parametric
  struct as API.** The signature of such a constructor, `Tuple{Type{P{T, …}} where {T, …}, …}`,
  gives its generic a `UnionAll` function type, which `generic_module` did not unwrap: the method
  read as one of an external generic, which is always API, and a new field gave a
  `FAIL: removed method`. The constructor of an exported or `public` parametric struct stays API.
  The rsync failure of `mutate.jl`, `pins.jl` and `run-tests.jl` under `~/Research/.scratch` does
  not reproduce and is recorded as K254.
