# The edge catalogue

The edges that critics found after round 1, split by kind of part. `plan-parts` writes a part's
*Decided at the edges* from the checklist for its kind, one line per edge with its answer. The
round-1 critic, `julia-critic`, `python-critic` or `part-critic`, reads the checklist for the
part's kind and probes every edge that the section does not decide. Each checklist stays at or
below 8 KiB (8,192 bytes UTF-8) and pairs 1-to-1 by `[XX-NN]` ID with a searchable evidence file
(`edges/<kind>-evidence.md`) holding full mechanisms, remedies, and attributions.

**An entry on a magnitude applies inside the range that the clause states.** Such an entry names an
extreme scale, a subnormal input, an overflow or an underflow. `NaN` and `Inf` apply always, and so
do a zero, an empty and a one-element input. Where a clause states no range, probe it at ordinary
magnitudes and at `1e±8`, and at no subnormal or overflowing input.

**An edge that a later round finds joins this catalogue.** After a loop, the dispatcher adds each
class of a *found late* defect that is not here yet: one short `[XX-NN]` trigger line in the kind's
checklist (keeping it at or below 8,192 bytes) and the full entry with the same `**[XX-NN]**` ID
and part attribution in its paired evidence file, through a pull request to the harness as step 6
of the build-part skill says. After the merge, the user's `harness update --apply` installs it.

**Contents**

- [Every part whose code takes numbers](#every-part-whose-code-takes-numbers)
- [Kinds of part](#kinds-of-part)

## Every part whose code takes numbers

The first two classes below recur in every kind of part, and a critic finds them one input per
round, each fix meeting the next input of the same class. **`plan-parts` decides both at plan
time**, in *Decided at the edges* of every part whose code takes a number, an array or an element
type, whatever its kind: one line per input below, with the answer and the test that holds it.

- **an element type that is not a concrete floating-point type:** an abstract `T` (`Any`, `Real`,
  `Number`), an `Integer` and a `Bool` input. Decide for each the result type, or the
  `ArgumentError` that refuses it, and test each with an empty and a non-empty input. A result
  type predicted from `T`, such as `typeof(one(T) / 1)` or storage of type `Matrix{T}`, fails for
  an abstract `T` where the base promoted (T, *a Runge–Kutta diagnostics plan*; the entry in *A
  type or an interface*)
- **a non-finite or an empty input, and an input at an end of the range:** `NaN` and `Inf`, an empty
  and a one-element array, and a scale at both ends of the range that the clause states, by a factor
  that is not a power of 2, in each precision the part claims. Decide for each whether the code
  returns a value, a status or an error. Form each product, square and norm so that it overflows
  only where its result does: scale before the product, or call `hypot` or `LinearAlgebra.norm`,
  not a hand-written sum of squares. Test each one at both ends of the range (SK, DK and CO, *the
  extensions of the solver package*; VC, the solver package; M2, *a particle remapping plan*)
- **a test that asserts distinct values from `hash`:** run it on the lowest and the newest supported
  Julia. On 1.12.7, 64 seeds gave 51 and 55 distinct noise vectors; on 1.13.5 all 64 (A, *the
  redesign of the optimiser package*)
- **a table of reference results whose rounding-sensitive cells are found by moved starts only:**
  four `Float32` cells differed on another Julia version or processor, and no moved start flagged
  them. Add runs with rounding noise inside the solve, and test the content of each perturbed run,
  not their number (A, *the redesign of the optimiser package*)

## Kinds of part

Read the checklist for the part's kind whole; search the paired evidence file by `[XX-NN]` ID when
you need the full mechanism or remedy.

| kind of part | prefix | checklist | evidence |
|:--|:--|:--|:--|
| A part that predicts what another tool reads or does | `PT` | `edges/predicts-tool.md` | `edges/predicts-tool-evidence.md` |
| A numerical method | `NM` | `edges/numerical-method.md` | `edges/numerical-method-evidence.md` |
| A type or an interface | `TI` | `edges/type-or-interface.md` | `edges/type-or-interface-evidence.md` |
| A tool that reads files or a tree | `RF` | `edges/reads-files-or-tree.md` | `edges/reads-files-or-tree-evidence.md` |
| A step that runs a user's script | `US` | `edges/runs-user-script.md` | `edges/runs-user-script-evidence.md` |
| A lint cleanup | `LC` | `edges/lint-cleanup.md` | `edges/lint-cleanup-evidence.md` |
| A migration of tests or of text | `MG` | `edges/migration.md` | `edges/migration-evidence.md` |
| A port of formal proofs | `FP` | `edges/formal-proofs.md` | `edges/formal-proofs-evidence.md` |
