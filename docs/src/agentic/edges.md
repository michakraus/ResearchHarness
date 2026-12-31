# Edges

An edge is an input at the border of what a part does: a `NaN`, an empty list, a path with a
space, the other floating-point precision. A spec that does not decide an edge leaves the answer to
the builder, and a critic that probes the edge finds the gap as a blocking defect. With several
open edges, each round of the loop finds one more, and the loop does not close. The harness
therefore keeps a catalogue of the edges that critics found, by the kind of part, and the planner
decides each one before the build. This page describes the catalogue and how it grows.

## The edge catalogue

The catalogue is split into an index file, `skills/build-part/edges.md`, and 16 per-kind files
under `skills/build-part/edges/` — one short checklist and one searchable evidence file for each
of the eight kinds of part. `edges.md` holds the head magnitude rules, four universal entries for
every part whose code takes numbers, and the `## Kinds of part` index table. `edges.md` and every
per-kind checklist stay at or below 8,192 bytes (8 KiB UTF-8), enforced by `harness test`.

An entry on a magnitude, such as a subnormal input or an overflow, applies only inside the
range that the clause states. `NaN` and `Inf` apply always. Where a clause states no range, a
critic probes at ordinary magnitudes and at `1e±8`.

| kind of part | prefix | checklist | evidence | entries |
|:--|:--|:--|:--|--:|
| a part that predicts what another tool reads or does | `PT` | `edges/predicts-tool.md` | `edges/predicts-tool-evidence.md` | 64 |
| a numerical method | `NM` | `edges/numerical-method.md` | `edges/numerical-method-evidence.md` | 139 |
| a type or an interface | `TI` | `edges/type-or-interface.md` | `edges/type-or-interface-evidence.md` | 60 |
| a tool that reads files or a tree | `RF` | `edges/reads-files-or-tree.md` | `edges/reads-files-or-tree-evidence.md` | 83 |
| a step that runs a user's script | `US` | `edges/runs-user-script.md` | `edges/runs-user-script-evidence.md` | 20 |
| a lint cleanup | `LC` | `edges/lint-cleanup.md` | `edges/lint-cleanup-evidence.md` | 5 |
| a migration of tests or of text | `MG` | `edges/migration.md` | `edges/migration-evidence.md` | 101 |
| a port of formal proofs | `FP` | `edges/formal-proofs.md` | `edges/formal-proofs-evidence.md` | 3 |

Each checklist bullet carries a kind-prefixed ID (`- [NM-03] ...`) and a short trigger that an
agent reads whole. Its paired evidence file (`*-evidence.md`) carries the matching
`- **[NM-03]** ...` entry with the full mechanism, remedy, and part attribution for on-demand
search, and has no byte-size cap. Two short checklist entries of `edges/numerical-method.md`:

```markdown
- [NM-03] Subnormal input, underflow to 0, near `floatmin` (within clause range)
- [NM-13] Tie decided by round-off (`w <= wprev / 2`)
```

The first kind (`edges/predicts-tool.md`) is a design rule more than a list. A guard or a renderer
predicts what another program reads, and each gap between the prediction and the program is a
defect. Its first entry says: fail closed or emit a canonical form, never emulate the other program.

## The cycle

<EdgesFigure />

*How the catalogue grows.* The planner writes the spec's *Decided at the edges* from the
catalogue. The builder builds to the spec, and the critic probes every edge of the part's kind that
the spec does not decide. A defect outside every clause of the spec, in a class that the catalogue
does not hold, becomes a new entry after the loop, and the next spec of that kind decides it. The critic
also reads the catalogue directly.

Each role uses the catalogue:

- **The planner** writes *Decided at the edges* from the checklist for the part's kind: one line
  per edge, with the answer. An edge that it cannot decide makes the part a `decision` part, which
  waits for you ([`plan-parts`](../components/skills.md#plan-parts)).
- **The spec gate** refuses a `build` part in `Packages/` or `Experiments/` whose sections lack
  *Decided at the edges* or *Tests catch*. A spec in the spec-delta format must pass
  `spec-validate.py` instead, and there each decided edge is a scenario of the delta
  ([Specs and gates](specs-and-gates.md#the-gates)).
- **The critic** of round 1 reads the checklist for the part's kind (searching the paired evidence
  file when needed), probes every edge that the section does not decide, then inputs that the
  builder did not try.
- **A fix builder** that adds a guard, an exit or a status reads the kind's checklist first, and
  tests its new rule on each class of edge that the rule can reach. A fix for one reproducer
  changes the result on other inputs too.
- **The arbitrator** reads `edges.md` and the kind's checklist when a loop does not converge,
  because a run of defects of one class points at an edge that nobody decided.

## How an entry is added

Each clause of a spec has a *domain*: the finite set of inputs that it names, such as the decided
edges or the named mutants. A failure inside the domain fails the clause and blocks the round. A
failure outside every domain is an other defect of the kind *found late*: the critic records it
with its reproducer, and it does not block. A verify round also records a defect outside the fix
diff as found late. A found-late defect shows an input class that the spec did not reach.

After the loop, `build-part` records each class of a found-late defect that the catalogue does not
hold: one short `[XX-NN]` trigger line in `skills/build-part/edges/<kind>.md` (keeping the
checklist at or below 8,192 bytes) and the matching full `**[XX-NN]**` entry with the part that
found it in `skills/build-part/edges/<kind>-evidence.md`. `build-reviewed` adds each class of
defect that its critic found and that the catalogue does not hold. The entries go to the harness in
a pull request of their own, with a changelog fragment, and after you merge it,
`harness update --apply` installs them. A skill that cannot open the pull request puts the entries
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

**In another language.** The checklists are by the kind of part, not by the language. The
checklists for a tool that reads files and for a migration apply to any language; the checklist
for a numerical method applies wherever floating point does.
