- **The edge catalogue names the placement of a whole-source test check.** A check of all of
  `src/` in one source file's mirror runs under `affected` only when that file's directory
  changes; `test/quality/` runs on any `.jl` change. `mutate.jl --warm` leaves those files out
  of its coverage and warm runs, so a quality check's mutants run with `--list`.
