- **`skills/build-part/edges.md` names a keyword guard written with `==` as an edge class.** For
  `missing`, `x == DEFAULT || throw(…)` raises a `TypeError` in place of the guard's
  `ArgumentError`; the remedy compares with `isequal` and tests `missing` and `nothing`. The docs
  page on edges counts 45 entries for a type or an interface.
