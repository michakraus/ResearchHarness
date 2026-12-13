- **`build-part`'s `edges.md` lists two more input classes of a type or an interface.** An index
  guard `i isa Integer && i ≥ 1` accepts `Bool`, and a guard on a collection of index pairs that
  skips the container type and each pair's length throws a `BoundsError` or a `MethodError` in place
  of the promised `ArgumentError`; a plan now decides both at the edges.
