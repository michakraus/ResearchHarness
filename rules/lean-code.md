---
paths: ["**/*.lean"]
description: Lean formalisation — statements and definitions are the review surface; Mathlib first; axioms checked; hypotheses witnessed; sources cited by label.
---

# Working on Lean code

## What a review reads

**The kernel checks every proof; nothing checks that a statement or a definition says what its
source says.** Spend review effort on statements and definitions. A proof that builds without
`sorry` needs a reader only for readability. A definition with a wrong convention makes every
theorem about it true and useless.

**A finished declaration depends only on `propext`, `Classical.choice` and `Quot.sound`.** Check
with `#print axioms` or the `lean_verify` tool. `sorry`, `admit`, `native_decide` and a new `axiom`
each add an axiom that this check shows, so finished work holds none of them.

## Mathlib first

Search Mathlib before you write a definition: `lean_local_search` for a name, `lean_leansearch`
for a statement in words, `lean_loogle` for a type pattern. Use Mathlib's definition. Where the
source uses another convention — a sign, an index order, a normalisation — define the source's
form and prove, in the same file, the lemma that relates it to Mathlib's.

## Witnesses for hypotheses

**Show that a theorem is not vacuous**: give an instance that satisfies all its hypotheses.
**Show that a hypothesis is needed** when the formalisation adds one that the source omits: prove
a counterexample without it. `lean_minimal_hypotheses` shows only that a proof uses a hypothesis,
not that the statement needs it. A missing hypothesis is a finding about the source only with a
counterexample.

## Citing the source

Cite a statement of a manuscript by its `\label` or its printed number, in docstrings and in
reports, never by a line number. A line number changes with every edit of the manuscript.

## Builds and snapshots

`lake build` prints `Build completed successfully` on success. A pipe after it reports the status
of its last command, so read that line, not the exit code.

`#guard_msgs` compares printed output, which depends on the `pp` options. `lake build` applies the
`leanOptions` of the lakefile, and `lake env lean <file>` does not. Set every `pp` option that a
snapshot depends on in the file itself, and use `#guard_msgs (whitespace := lax)` so that a change
of line breaks alone does not fail it.
