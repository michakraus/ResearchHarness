- **The edge catalogue names the placement of a whole-source test check.** A check of all of
  `src/` in one source file's mirror runs under `affected` only when that file's directory
  changes; `test/quality/` runs on any `.jl` change, and `mutate.jl --warm` leaves those files out.
