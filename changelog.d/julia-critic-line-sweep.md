- **`julia-critic` sweeps every line that a diff adds or changes in `src/`, as round-1 step 5,
  and reports a *Line sweep* table.** Each arithmetic expression gets the *Hostile inputs* against
  D10, D32 and D33, and each argument entry gets other axes, aliasing, overlapping views, the ends
  of its domain and each of its forms against D1, D8 and D13. A verify round sweeps the lines of
  the fix diff. The critics probed by clause, and CodeRabbit found 75 correctness defects in one
  week on lines that no clause named, most of them in classes that `evidence.md` and
  `defensive-julia.md` already list.
