---
name: latex-revision
description: "Run a revision pass over a LaTeX manuscript with authored change markings: struck-out old text, coloured new text, comments and margin circles per author. Triggers on: revise this paper, do a revision pass, mark the changes, \\chg, \\added, \\cmt, \\chgdisplay, \\chgmath, chgblock, markchanges, address the referee report, respond to the reviewers, which changes are still unreviewed, accept the changes, strip the change markings, typeset it clean. Covers the marking macros, the author argument of an agent, the review lifecycle, and the scripts/ verification convention."
---

# LaTeX revision passes

Every change to a manuscript is **marked with its author**, and replaced text stays visible as
**strike-through** instead of being deleted. The markings are a **review queue**: a marked passage
is one that the author has not yet accepted. Removing a marking asserts that a human reviewed and
accepted the change. That is the whole point of the mechanism, and the reason a "tidy up the
markup" pass is destructive.

**Contents**

- [The macros](#the-macros)
- [An agent's markings](#an-agents-markings)
- [Lifecycle](#lifecycle)
- [Rules](#rules)
- [Every claim gets a script](#every-claim-gets-a-script)
- [The author reorganises deliberately](#the-author-reorganises-deliberately)
- [Frozen snapshots](#frozen-snapshots)
- [Report](#report)

## The macros

A shared preamble defines them. The document adds only the dated comment of the pass.

| macro | marks |
|:--|:--|
| `\chg[note]{who}{old}{new}` | a change: `old` struck out, `new` in the author's colour |
| `\chg[note]{who}{old}{}` | a deletion |
| `\added[note]{who}{new}` | an addition |
| `\cmt{who}{text}` | a comment, in a framed block of its own that breaks across pages |
| `\cmt*{who}{text}` | a short comment inside the line |
| `\chgdisplay[note]{who}{old math}` | a removed or replaced display, struck out, placed directly after the new display |
| `{\chgmath{who} …}` | changed or added mathematics inside a display |
| `\begin{chgblock}{who} … \end{chgblock}` | a block of several paragraphs, an environment or a figure |

`who` is the author: a human's initials, or **an emoji for an agent**, shown as its Twemoji
image. Each author gets a
colour and a circle in the outer margin. `\markauthor[colour]{who}{Name}` fixes an author's colour
and name, and `\markauthorlegend` lists the authors. `\markchangesfalse` typesets the document
clean: the new text stays, and the struck text, the comments and the circles go.

The markings carry no numbers. A document that needs numbered changes, for a response letter or an
addendum that cites them, fills the empty hook `\chgmarkhook{who}` in its own preamble; `\chg`,
`\added`, `\cmt` and `\chgdisplay` call it with their author, and `\chgmath` and `chgblock` do not.

## An agent's markings

- **Each agent marks with an emoji of its own: Claude with the crab 🦀 (U+1F980).** The robot 🤖
  (U+1F916) is for an agent without an emoji of its own. Another agent takes another emoji, so
  that each agent shows in a colour of its own. Never an agent's initials, never the user's.
  Name the agent and its emoji in the dated comment of the pass and in the changelog.
- **Never accept a change.** Accepting is stripping a marking and keeping its new text. Only a
  human accepts a change, and an agent strips a marking only on that human's explicit instruction,
  naming which markings.
- **Leave a question for the author as `\cmt{🦀}{…}`**, with the agent's own emoji, not as a
  LaTeX `%` comment.

## Lifecycle

| state | meaning |
|:------|:--------|
| marked with an emoji, such as 🦀 or 🤖 | an agent's change, awaiting review |
| marked with a human's initials | a co-author's change, awaiting the other authors |
| unmarked | **accepted** |

## Rules

- **Keep replaced text as strike-through.** Never delete replaced text in a review pass.
- **Protect fragile commands inside `{old}`.** `ulem`'s `\sout` fails on unboxed citations,
  cross-references, and complex inline mathematics. Wrap `\cite`, `\citet`, `\citep`, `\ref`,
  `\eqref`, `\Cref`, and complex `$…$` expressions in `\mbox{…}` inside the struck argument. Split
  multi-citation lists into separate `\mbox{\citet{…}}` calls so lines can break cleanly.
- **Mark display equations with `\chgmath` and `\chgdisplay`.** Colour the changed portion with
  `{\chgmath{who} …}` and place `\chgdisplay{who}{old math}` directly after the display. A purely
  added display is `{\chgmath{who} …}` around its whole content. Place `\label{…}` outside the
  marking.
- `\markchangesfalse` typesets clean. Do **not** delete the macros to produce a clean build.

## Every claim gets a script

```latex
\newcommand{\us}{\_\allowbreak}         % underscore that permits a line break
\newcommand{\script}[1]{\texttt{#1}}
```

A derivation, identity, constant or convergence statement is checked by a script in `scripts/`
and cited with `\script{}`. Julia, per the global rule — `SymPyPythonCall.jl` only where Julia
has no equivalent, harness in Julia.

**A control that cannot fail proves nothing.** `so(3)` used as a Jacobi control satisfies the
identity because it is Bianchi class A, a reason unrelated to the property under test. It passes
for everything, including what it must exclude. State what would make each check fail, and run
that case too.

## The author reorganises deliberately

Moved, reordered or rewritten text is an authorial decision, not drift. Fix only what the move
broke — a dangling `\ref`, a duplicated sentence, a now-unused macro. Do not restore the
previous order and do not rewrite prose you were not asked about.

## Frozen snapshots

`arXiv_v1` and its siblings are what was submitted. They do not change — not the `.tex`, not the
`.bib`, not during a bibliography consolidation.

## Report

List, per pass: the author argument used and what it marked, what was accepted and on whose
instruction, which claims got a new `scripts/` check, and what was left marked for the author.
