# The spec-delta format of a part

The spec of a part of tier `build` or `reviewed` in a new plan. A plan whose parts already have
their spec sections keeps them.

**Contents**

- [Where it lives](#where-it-lives)
- [The header](#the-header)
- [The four sections](#the-four-sections)
- [What each block must do](#what-each-block-must-do)
- [A device check runs from a Kaimon session](#a-device-check-runs-from-a-kaimon-session)
- [The decisions and the loop](#the-decisions-and-the-loop)
- [The validator](#the-validator)

## Where it lives

`Tasks/Evidence/<task file's name>/<part>/spec.md`, with its check scripts in `checks/` beside it.
The part's `sections` cell is `spec, §V, §L`: `spec-bundle.py` copies the file whole into the
bundle and names its directory as `$SPEC`, and `spec-gate.py` runs `spec-validate.py` on it.
The task file keeps the row, the collision map, §V, §L and the state; the spec keeps the rest.

## The header

```markdown
# <part> · <repository>: <one line>

**Base.** <Repository> `<commit>` (`origin/main`). <Each other repository a check reads, at its commit.>

**Running a check.** Every `check:` runs from the root of a <Repository> tree: the base for §1, the
head for §3. `$SPEC` is the directory of this file. <What else a check needs.>

**Tier:** <tier>. **Language:** <python | julia>. **Collision row:** <the files> | <part>; <the other parts that touch them, or none>.
```

**The `**Language:**` line picks the builder and the critic** of a `build` part: `python` gives
`python-builder` and `python-critic`, `julia` gives `julia-builder` and `julia-critic`. Write it for
every `build` part; `build-part` reads the repository's manifests only where the line is missing.

## The four sections

| section | holds |
|:--|:--|
| `## 1 · Living spec — <Repository> at <commit>` | each fact of the base that the change relies on, as a requirement with scenarios whose `check:` passes on the base |
| `## 2 · Change proposal` | **Why**, **In scope**, **Out of scope** (with the part that owns each item), **Files**, **Commits**, **Seams**, **Reads** |
| `## 3 · Delta` | `### MODIFIED Requirements`, `### ADDED Requirements`, `### REMOVED Requirements`, each with its requirements |
| `## 4 · What stays from the plan` | the named mutants as a table `\| MU<n> \| change \| kept test \|`, the decisions that bind the part, the decisions of the spec's writer, *Traps* |

A requirement and its scenarios:

```markdown
### Requirement: <name>

<The statement, with SHALL or MUST.>

#### Scenario: <name>

- WHEN <concrete inputs>
- THEN <the observable result>
- domain: <the inputs and parameters where the reference's property holds; only where a reference is named>
- check: `<command>`; `<command>`
- catches: MU<n>, <the mutant>: <the kept test that kills it> | none — <reason>
```

## What each block must do

- **A premise for each fact, and for each API convention a clause depends on.** An argument's
  meaning (an order or a degree, a size or a count), an index base, a unit, a sign or a scaling
  convention: the premise's check reads the convention from the code of the base. A spec that says
  "spline degree 3" for a constructor that takes the order `p + 1` builds degree 2; a premise that
  reads the basis's `p` stops it before a build.
- **A premise asserts what this part's own §1 requirement needs, and says nothing about another
  part's records.** A premise that forbids a sibling part's known-issue IDs goes red the moment that
  sibling merges, for a reason that has nothing to do with this part, and the loop spends a round on
  it. Assert this part's own IDs by number. Where the ID the base ends at is itself a fact the
  requirement states, assert that ID, and expect to re-run the premise when the base moves — that
  failure is the signal that the base changed, and it is worth its cost. A premise that forbids an ID
  the requirement never mentions buys nothing and costs the same round.
- **A domain for every qualitative clause that a check enforces.** A requirement that names a
  reference output — `reference:` in its heading or statement — states in each scenario the
  domain where the reference's property holds: the parameters, the defaults, the range. A sign
  taken from a reference without the reference's parameter range fails at the parameters the
  script uses.
- **Each decided edge is a scenario** of the delta, from the checklist for the part's kind under
  `~/.claude/skills/build-part/edges/` (indexed in `~/.claude/skills/build-part/edges.md`). An edge
  you cannot decide is a question to the user now.
- **A named mutant is killed by a kept test**, never by a one-time command. A scenario whose check
  is its own evidence, such as a run's output, says `catches: none —` with the reason.
- **A MODIFIED requirement keeps every scenario of its living requirement**, with the new THEN.
- **A block stands on its own.** A WHEN, a THEN or a domain that says "as in §", "unchanged" or
  "see" fails the validator.
- **A check writes only under `$OUT`.** A check that needs a clean clone or a run directory makes it
  there. The delta's checks run in the order of the file and share one `$OUT`, so a check that
  produces the outputs comes before the checks that read them.
- **A check that reads another repository** pins its commit itself, from `$RESEARCH_ROOT`.
- **A grep that asserts an absence finds its target first.** Each pattern of a check that must
  find nothing on the head also runs as a premise on the base, where it must find the hits the
  change removes, with their count. A pattern that matches nothing on the base cannot fail on the
  head. `git grep` on this Mac ignores `\b`, `\s`, `\w` and `\d` without `-P`; the validator's rule
  10 refuses such a pattern. Use `git grep -P`, or `[[:space:]]` and explicit boundaries.
- **A check that needs a device ends its bullet with `(device: metal)`.** The Bash sandbox has no
  GPU, so the validator runs such a command only with `--devices metal`, and reports it as
  `not run` and the spec as `UNMEASURED` otherwise, never as a pass.

## A device check runs from a Kaimon session

A Kaimon session runs outside the Bash sandbox and has the GPU. Start one on the part's repository
(`start_session(project_path = <checkout>, private = true)`; Kaimon accepts any project path), and
send `ex(e = "1 + 1")` until it answers: a session that gets a command while it still starts can
stall, and then only `shutdown` and a new session help. Launch the validator from it as a detached
process that writes a log, because a call that prints nothing for 10 minutes times out:

```julia
run(Cmd(`bash -c 'python3 Harness/scripts/spec-validate.py "<spec>" --repo <checkout> --devices metal > <log> 2>&1; echo "EXIT=$?" >> <log>'`; dir = expanduser("~/Research")); wait = false)
```

Read the log from Bash; its last lines are the verdict and `EXIT=<n>`. The same route runs
`spec-gate.py … --devices metal` and the gate's `spec-validate.py --head … --devices metal`. Shut
the session down after the run.

## The decisions and the loop

The loop writes into the spec, below the four sections, under `## Decisions`: each
`**Decided (…)**` and `**Recommendation (…)**` line and the `**The loop:**` line, in the forms
that `build-part` and `build-reviewed` give. The validator reads only the four sections.

## The validator

```bash
cd ~/Research && python3 Harness/scripts/spec-validate.py "Tasks/Evidence/<file>/<part>/spec.md" --repo <main checkout of the part's repository>
```

Its header lists the rules. **Planning ends when it passes**: the structure, and every premise run
on the base commit, the device premises included. `UNMEASURED` is not a pass: run it again from a
Kaimon session with `--devices`. After a `lake:` line, no device helps: bring the main checkout's
`.lake/packages` to the base, or run the validator with `--base` on a built worktree at the base.
A failing premise is a false fact of the plan: fix the spec, or ask the user.
`spec-gate.py` runs the same check for every part whose cell names `spec`.
