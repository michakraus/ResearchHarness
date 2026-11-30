- **`edges.md` names two classes of a guard that checks the wrong thing.** A guard on the values of
  an array argument that leaves its shape unchecked, so a shape that broadcasts passes, and a guard
  on a scalar parameter that runs before its conversion to the element type, so an overflow to
  `Inf` or a positive value that rounds to 0 passes.
