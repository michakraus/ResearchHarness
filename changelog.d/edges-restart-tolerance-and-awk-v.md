- **`skills/build-part/edges.md` lists a continued run held to the tolerance of a single run.**
  A run split at a step and continued differs from one run by a few ulp at the restart, and a
  projection that carries its last correction doubles that difference at each step, so a fixed
  `8 eps` failed after 10 steps. The edge asks for a bound derived from the growth per step, with
  the guarded defect still far outside it.
- **`skills/build-part/edges.md` lists a regular expression passed to `awk` through `-v`.** `awk`
  processes the escapes of a `-v` value, so gawk turns `\(` into `(`, a group, and a check for a literal
  `(` fails on a correct tree. The edge asks for the expression through the environment, read as
  `ENVIRON["re"]`, and one run of the check on a tree that must pass.
- **The docs page on edges counts 104 entries for a numerical method and 79 for a tool that reads
  files**, with the two new entries.