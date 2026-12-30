# A port of formal proofs — evidence

Full mechanisms, remedies, and attributions for `formal-proofs.md`. Search by ID (`[FP-NN]`).

- **[FP-01]** **a ported Lean file that keeps imports its proofs do not use:** the prototype's imports come
  along, the build passes, and no check reads them. Elaborate the file once without each Mathlib
  import that the spec does not name (B and B2, *a plan that ports a book's Lean prototype*)
- **[FP-02]** **a ported docstring that states more than its theorem:** the docstring repeats the source's
  hypotheses and conclusions while the statement takes fewer. Read each docstring against its
  binder list, not against the source (F, *a plan that ports a book's Lean prototype*)
- **[FP-03]** **a findings check that lists the correction numbers it requires:** a findings section that
  omits a correction which a claimed counterexample formalises still passes, because the list
  comes from the spec's prose. Derive the list from the claims' anchors and their
  counterexamples (H, *a plan that ports a book's Lean prototype*)
