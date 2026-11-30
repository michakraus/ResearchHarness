---
name: latex-revision
description: "Run a revision pass over a LaTeX manuscript with colour-marked changes and struck-out old text. Triggers on: revise this paper, do a revision pass, mark the changes, \\chg, \\chgdisplay, \\fixed, \\added, \\rev, markchanges, address the referee report, respond to the reviewers, which changes are still unreviewed, strip the change markings, typeset it clean. Covers the strike-through and pass-colour marking macros, the review lifecycle, and the scripts/ verification convention."
---

# LaTeX revision passes

Changes to a manuscript are **colour-marked**, and replaced text stays visible as **strike-through**
instead of being deleted. The markings are a **review queue**: a marked passage is one the author
has not yet accepted. Removing the markings asserts the change was reviewed. That is the whole
point of the mechanism, and the reason a "tidy up the markup" pass is destructive.

## The preamble block

A shared preamble that the document inputs may define these macros already. Then the document adds
only the dated comment of the pass, and a new colour where a pass needs one; a second definition
stops LaTeX with `Command \fixed already defined`.

For a review pass that preserves replaced text as strike-through, numbered **C1**, **C2**, … in
typesetting order:

```latex
\newif\ifmarkchanges  \markchangestrue
\definecolor{chgcolor}{HTML}{9558B2}          % numbered review changes
\usepackage[normalem]{ulem}
\let\xout\relax % only \sout of ulem is used; a document may define its own \xout
\newcounter{chg}
\makeatletter
\newcommand{\chgtag}{%
  \ifmeasuring@
    \textsuperscript{\textbf{C\the\numexpr\value{chg}+1\relax}}%
  \else
    \refstepcounter{chg}\textsuperscript{\textbf{C\arabic{chg}}}%
  \fi
}
\makeatother
\newcommand{\chgcomment}[1]{\if\relax\detokenize{#1}\relax\else\,[\textit{#1}]\,\fi}
\DeclareRobustCommand{\chg}[3][]{\ifmarkchanges{\color{chgcolor}\chgtag
  \if\relax\detokenize{#2}\relax\else\sout{#2}\,\fi#3\chgcomment{#1}}\else#3\fi}
\DeclareRobustCommand{\chgnote}[1]{\ifmarkchanges{\color{chgcolor}\chgtag\,[\textit{#1}]}\fi}
\newcommand{\chgdisplay}[2][]{\ifmarkchanges\begin{equation*}\mbox{\color{chgcolor}\chgtag\footnotesize\sout{$\displaystyle #2$}\chgcomment{#1}}\end{equation*}\fi}
\newcommand{\chgmath}{\ifmarkchanges\color{chgcolor}\fi}
\newcommand{\chgmathtag}{\ifmarkchanges\mbox{\color{chgcolor}\chgtag}\,\color{chgcolor}\fi}
\newenvironment{chgblock}{\ifmarkchanges\color{chgcolor}\fi}{}
\AtBeginDocument{\ifmarkchanges\setlength{\emergencystretch}{3em}\fi}
\makeatletter
\AtBeginDocument{\ifmarkchanges\@ifpackageloaded{caption}{\captionsetup{singlelinecheck=false}}{}\fi}
\makeatother
```

For colour-only pass highlights (`fixcolor`, `addcolor`, and a later pass in `revcolor`):

```latex
% Verification pass <date>: corrections and additions are colour-marked.
% Set \markchangesfalse to typeset the document clean.
\newif\ifmarkchanges  \markchangestrue
\definecolor{fixcolor}{HTML}{CB3C33}          % corrected existing material
\definecolor{addcolor}{HTML}{4063D8}          % newly added material
\definecolor{revcolor}{HTML}{389826}          % a later pass
\newcommand{\fixed}[1]{\ifmarkchanges\textcolor{fixcolor}{#1}\else#1\fi}
\newcommand{\added}[1]{\ifmarkchanges\textcolor{addcolor}{#1}\else#1\fi}
\newcommand{\rev}[1]{\ifmarkchanges\textcolor{revcolor}{#1}\else#1\fi}
\newenvironment{fixedblock}{\ifmarkchanges\color{fixcolor}\fi}{}
\newenvironment{addedblock}{\ifmarkchanges\color{addcolor}\fi}{}
\newenvironment{revblock}{\ifmarkchanges\color{revcolor}\fi}{}
\newcommand{\fixmath}{\ifmarkchanges\color{fixcolor}\fi}
\newcommand{\addmath}{\ifmarkchanges\color{addcolor}\fi}
\newcommand{\revmath}{\ifmarkchanges\color{revcolor}\fi}
```

Note the environments are **not** called `newblock`: `\newblock` is a LaTeX bibliography command
and `plainnat` uses it.

## Lifecycle

| state | meaning |
|:------|:--------|
| wrapped in this pass's markings (`\chg` / `\chgdisplay` or pass colour) | new, awaiting review |
| wrapped in an older colour | from an earlier pass, still unaccepted |
| unwrapped | **accepted** |

Rules:

- **Keep replaced text as strike-through.** Use `\chg[comment]{old}{new}` for prose changes,
  `\chg{}{new}` for pure additions, `\chg{old}{}` for pure deletions, and `\chgnote{comment}` when
  no text is struck. Never delete replaced text in a review pass.
- **Protect fragile commands inside `{old}`.** `ulem`'s `\sout` fails on unboxed citations,
  cross-references, and complex inline mathematics. Wrap `\cite`, `\citet`, `\citep`, `\ref`,
  `\eqref`, `\Cref`, and complex `$…$` expressions in `\mbox{…}` inside the struck argument. Split
  multi-citation lists into separate `\mbox{\citet{…}}` calls so lines can break cleanly.
- **Mark display equations with `\chgmath` and `\chgdisplay`.** Inside a modified display equation,
  colour the changed portion with `{\chgmath …}` and place `\chgdisplay[comment]{old math}`
  directly after the display. Use `\chgmathtag` for a purely added display equation, and `chgblock`
  around a multi-line added block. Place `\label{…}` outside `\chg`.
- **Never strip a marker you did not resolve.** Stripping is the accept action.
- A new pass gets a **new colour**. Reusing the previous one destroys the distinction between
  what has been reviewed and what has not.
- Inside displayed maths without strike-through, use `\fixmath` / `\addmath` / `\revmath`;
  `\textcolor` does not survive every maths context.
- `\markchangesfalse` typesets clean. Do **not** delete the macros to produce a clean build.

## Every claim gets a script

```latex
\newcommand{\us}{\_\allowbreak}         % underscore that permits a line break
\newcommand{\script}[1]{\texttt{#1}}
```

A derivation, identity, constant or convergence statement is checked by a script in `scripts/`
and cited with `\script{}`. Julia, per the global rule — `SymPyPythonCall.jl` only where Julia
has no equivalent, harness in Julia.

**A control that cannot fail proves nothing.** The recorded case: `so(3)` used as a Jacobi
control satisfies the identity because it is Bianchi class A, a reason unrelated to the
property under test. It passed for everything, including what it was meant to exclude, and an
erratum followed. State what would make each check fail, and run that case too.

## The author reorganises deliberately

Moved, reordered or rewritten text is an authorial decision, not drift. Fix only what the move
broke — a dangling `\ref`, a duplicated sentence, a now-unused macro. Do not restore the
previous order and do not rewrite prose you were not asked about.

## Frozen snapshots

`arXiv_v1` and its siblings are what was submitted. They do not change — not the `.tex`, not the
`.bib`, not during a bibliography consolidation.

## Report

List, per pass: what was marked and in which colour, what was stripped (i.e. accepted) and on
whose instruction, which claims got a new `scripts/` check, and what was left marked for the
author. Never strip on your own initiative.
