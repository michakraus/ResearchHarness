- **`skills/build-part/edges.md` adds a numerical edge for a precision wider than `Float64`.**
  A part that moves a path from a local copy to a dependency's routine that only LAPACK types
  reach can break a `BigFloat` caller that the base accepted. A spec that decides only `Float32`
  and `Float16` leaves that type open, so the part now decides every element type the base
  accepts. The docs page on edges counts 105 entries for a numerical method.
