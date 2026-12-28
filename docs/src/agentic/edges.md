# Edges

An edge is an input at the border of what a part does: a `NaN`, an empty list, a path with a
space, the other floating-point precision. A spec that does not decide an edge leaves the answer to
the builder, and a critic that probes the edge finds the gap as a blocking defect. With several
open edges, each round of the loop finds one more, and the loop does not close. The harness
therefore keeps a catalogue of the edges that critics found, by the kind of part, and the planner
decides each one before the build. This page describes the catalogue and how it grows.

## The edge catalogue

The catalogue is one file of the harness, `skills/build-part/edges.md`. It has about 400 entries,
one bullet each, in eight sections, one for each kind of part. A first section opens with two
classes that every part whose code takes numbers decides at plan time, whatever its kind: element
types that are not concrete, and non-finite inputs, empty inputs and the ends of the range. Two
edges of numerical tests follow them.

An entry on a magnitude, such as a subnormal input or an overflow, applies only inside the
range that the clause states. `NaN` and `Inf` apply always. Where a clause states no range, a
critic probes at ordinary magnitudes and at `1e±8`.

| kind of part | entries |
|:--|--:|
| a part that predicts what another tool reads or does | 64 |
| a numerical method | 118 |
| a type or an interface | 55 |
| a tool that reads files or a tree | 79 |
| a step that runs a user's script | 20 |
| a lint cleanup | 5 |
| a migration of tests or of text | 100 |
| a port of formal proofs | 3 |

An entry names the class of input. Most entries also give the mechanism of the failure and the
remedy, and a new entry names the part that found it. Two short entries of the section for a
numerical method:

```markdown
- a subnormal input; a result that underflows to zero; an anchor value near `floatmin`
- a tie that round-off decides, for example a safeguard of the form `w <= wprev / 2`
```

The first section is a design rule more than a list. A guard or a renderer predicts what another
program reads, and each gap between the prediction and the program is a defect. Its first entry
says: fail closed or emit a canonical form, never emulate the other program.

## The cycle

<EdgesFigure />

*How the catalogue grows.* The planner writes the spec's *Decided at the edges* from the
catalogue. The builder builds to the spec, and the critic probes every edge of the part's kind that
the spec does not decide. A defect outside every clause of the spec, in a class that the catalogue
does not hold, becomes a new entry after the loop, and the next spec of that kind decides it. The critic
also reads the catalogue directly.

Each role uses the catalogue:

- **The planner** writes *Decided at the edges* from the section of the part's kind: one line per
  edge, with the answer. An edge that it cannot decide makes the part a `decision` part, which
  waits for you ([`plan-parts`](../components/skills.md#plan-parts)).
- **The spec gate** refuses a `build` part in `Packages/` or `Experiments/` whose sections lack
  *Decided at the edges* or *Tests catch*. A spec in the spec-delta format must pass
  `spec-validate.py` instead, and there each decided edge is a scenario of the delta
  ([Specs and gates](specs-and-gates.md#the-gates)).
- **The critic** of round 1 probes every edge of the part's kind that the section does not decide,
  then inputs that the builder did not try.
- **A fix builder** that adds a guard, an exit or a status reads the section first, and tests its
  new rule on each class of edge that the rule can reach. A fix for one reproducer changes the
  result on other inputs too.
- **The arbitrator** reads it when a loop does not converge, because a run of defects of one class
  points at an edge that nobody decided.

## How an entry is added

Each clause of a spec has a *domain*: the finite set of inputs that it names, such as the decided
edges or the named mutants. A failure inside the domain fails the clause and blocks the round. A
failure outside every domain is an other defect of the kind *found late*: the critic records it
with its reproducer, and it does not block. A verify round also records a defect outside the fix
diff as found late. A found-late defect shows an input class that the spec did not reach.

After the loop, `build-part` records each class of a found-late defect that the catalogue does not
hold, as one line in the section of the part's kind, with the part that found it. `build-reviewed`
adds each class of defect that its critic found and that the catalogue does not hold. The line
goes to the harness in a pull request of its own, with a changelog fragment, and after you merge
it, `harness update --apply` installs it. A skill that cannot open the pull request puts the line
into its report.

## The limits

- **The catalogue only grows.** No rule removes an entry yet.
  **[Planned](../planned.md#edge-removal):** an entry goes when a deterministic check catches its
  class, or when it duplicates another entry. A class that a [static check](static-checks.md)
  catches no longer needs a line that the planner reads.
- **An entry names a class, not a test.** The planner still decides what the code does at the edge,
  and the builder still writes the test.
- **The catalogue is written for the packages of one tree.** Its entries name packages by their
  role, such as "the integrator package", so the text stays true when a package is renamed.

**In another language.** The sections are by the kind of part, not by the language. The sections
of a tool that reads files and of a migration apply to any language; the section of a numerical
method applies wherever floating point does.
