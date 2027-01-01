---
name: build-reviewed
model: large
description: "Build one part of a decomposed task file whose tier cell is reviewed: one part-builder, one blind part-critic, at most one fix round by a new part-builder, and the dispatching session's own read before the finish. Triggers on: build this reviewed part, take the next reviewed part, run part T, build the small part. The dispatching session decides the questions inside the part and takes real decisions to the user; no advisor and no arbitrator run. A FAIL that the fix round does not close goes to the user. Use the build-part skill for a part of tier build, and the plan-parts skill to choose a part's tier."
---

# A reviewed part: one critic, one fix round

A part of tier `reviewed` is a small code change with a fast gate: a script, a tool, a check, a
change to a test layout.
One builder builds the part. One fresh critic judges it blind, once. A new builder takes each later
round: a decided question, the fix and the finish. This session reads the result before the
finish.

**Contents**

- [1 · Choose the part and check its spec](#1--choose-the-part-and-check-its-spec)
- [2 · Spawn the builder](#2--spawn-the-builder)
- [3 · One critic](#3--one-critic)
- [4 · Read the verdict](#4--read-the-verdict)
- [5 · Your read, then the finish](#5--your-read-then-the-finish)
- [What this skill does not do](#what-this-skill-does-not-do)

**Run this in a session on the large model.** This session decides the questions inside the part
and reads the diff, so it is a reviewer, not only a dispatcher.

## 1 · Choose the part and check its spec

```bash
cd ~/Research && awk -f Harness/scripts/parts-table.awk "Tasks/<file>.md"
```

Take the part the user names, or the first part of tier `reviewed` that is `open`, has no unmerged
`blocked by` part, and collides with no part `in progress`. Check every `PR #NN in review` cell
with `gh pr view` first, as `build-part` says.

Read the part's sections and the file's §V and §L by line range. **The spec needs a *Done when*
whose clauses a command can check, and §V or §L must name the gate.** A part in `Packages/` or
`Experiments/` also needs *Decided at the edges* and *Tests catch*:
`python3 Harness/scripts/spec-gate.py "Tasks/<file>.md" <part>`. Write what is missing into the
section yourself, marked `(dispatcher, <date>)`, and commit the task file. An edge that changes a
public answer or picks between designs is the user's: ask, and go on with the next part.

**A part whose `sections` cell names `spec` has its spec in the spec-delta format**, and
`spec-gate.py` checks it wherever it lies. An `UNMEASURED` spec needs its device or Lake premises
run first, as `build-part`'s spec gate says. An `INVALID` spec does not start: set the state to
`waiting for the user — the spec fails spec-validate.py: <the first error line>`. For such a part,
write its bundle as `build-part` says, pass the bundle's path to every builder and the critic, and
write each decision and the loop's line into the spec's `## Decisions`, not the task file.

Set the state cell to `in progress`.

## 2 · Spawn the builder

Spawn `part-builder`; its frontmatter sets its tier. Pass the task file, the part, its
`PART` row and the `COLLISION` rows that name it, verbatim. Read `git remote get-url origin` first:
outside the user's own organisations, a push or a pull request needs the user's approval.

- **A part in `Packages/` or `Experiments/`**: `cd` into the repository as a Bash call of its own,
  then spawn with `isolation: "worktree"`.
- **A part that commits to `main`** (the plan's §L says so): spawn it in a worktree the same way,
  or without isolation from the repository, as §L says.

**Spawn a new `part-builder` for each later round; never `SendMessage` the last one.** A critic
takes 6–23 minutes, so a resumed builder finds its 5-minute cache expired and writes its whole
context again: 158–362 k tokens at each resume. A new one starts from the reports. First `cd` into
the builder's directory as a Bash call of its own, then the `Agent` call, without isolation. Pass
the task file, the part, its rows, the directory, the branch, the base, the head, the round, and the
last builder's report as the handoff note.

**A report whose *Question for the dispatcher* is not `none` holds the critic back.** Decide it from
the part's sections and the evidence, and write the decision into the section as
`**Decided (dispatcher, <date>):** <decision>`. Commit the task file, and spawn a new builder with
`Round: build`, the section and the line. Where the question changes a public answer, picks
between designs, or weakens the *Done when*, ask the user instead, and set the state to
`waiting for the user — <question>`.

A run under *Left for the dispatcher* goes to `julia-test-runner` (no `model` parameter), or you run
it yourself when it is short. Spawn a new builder with `Round: build`, the run's verdict line and
its failures.

## 3 · One critic

**A report with no *Mutants* table, or with an open survivor in it, is not ready.** The builder
writes and runs a mutant per guard, branch, comparison and decided edge of its change, and closes
or justifies each survivor. The fix round runs only the mutants that its fix touches (*A fix
round's mutants* in `~/.claude/skills/build-part/evidence.md`). **A report with no *Text checked*
table is not ready either**: as its last step of every round, the builder rereads each text line
that its diff adds, changes or makes false, and fixes the false ones. Spawn a new builder with
`Round: build` and that gap.

When the builder returns `ready for critic`, spawn **one** `part-critic`, without isolation. Pass the task file, the part, the builder's directory, the
base and the head. **Never pass the builder's report.** For a part whose gate runs longer than 5
minutes, spawn `julia-test-runner` on the head in the same message. **The gate of a spec-delta
part** adds the spec's checks after the gate, as *The gate of a spec-delta part* in `build-part`
says, and CI: push the branch with `git push -u origin <branch>`, then start and read its jobs as
the *CI* item of that skill's rule on CI and CodeRabbit says, and wait only for *The jobs that
count* of the same rule. This part has no draft, so its waiter
is `gh run watch <id> -R <owner>/<repo> --exit-status --interval 60`, one for each run. That command
waits for every job of the run: for a run with macOS or Windows jobs that do not count, set a
one-shot timer of 10 minutes instead, where your frontend has a scheduler, read the jobs with
`gh run view <id> -R <owner>/<repo> --json jobs`, and set it again until each job that counts has
ended. A job that runs only for a pull request waits for the pull request of the finish, not for the
user, and does not hold the finish back. Where the finish pushes to `main`, name the job in your
report as not run. A failed check, or a failed CI job that counts, fails the gate.

The critic's report is finished when it holds `Verdict:` and its evidence table. Otherwise spawn a
new critic once.

Once the critic returns, run each row of the critic's *Left for the dispatcher* in a context with
no call limit, as `build-part` says in its step 4: `julia-test-runner` for a Julia command, your
own background Bash call otherwise. A result other than the row's expected one is a blocking
defect, given to the fix builder verbatim with the row; a row with no verdict is never a pass.

## 4 · Read the verdict

- **PASS, the gate green, and each row of the critic's list as expected** — go to 5.
- **FAIL**, or a row of the critic's list not as expected — spawn a new builder with `Round: fix`,
  the critic's *Blocking defects* and *Other defects* verbatim, the rows not as expected, and the
  gate's failures. Add no instruction of your own; a decision goes into the
  section first, as in 2. When the builder returns `ready for review`, **check the fix yourself**:
  run each reproducer of the critic and each row of its list that was not as expected, run the
  gate, and read `git diff <judged head>..HEAD`. Each blocking defect is closed, each such row
  gives its expected result, and the fix diff adds nothing outside it.
  - All closed — go to 5.
  - **One is open, or the fix breaks a clause** — stop. Set the state to
    `waiting for the user — <the open defect>`, and report it with your recommendation: one more
    fix round, a change of design, a narrower clause, or the full loop of `build-part` from the
    base. No second critic runs without the user's decision.

**A blocking defect whose cause is the harness** — a tool, the environment, a moved `main` — is
not the part's. Repair it, and run the critic again.

## 5 · Your read, then the finish

Read `git diff <base>...HEAD` once against the *Done when* and the critic's evidence table. Your
read is the last check, not a second critic: a doubt you can show with a command goes to the
builder as a blocking defect, under 4. Then spawn a new builder with `Round: finish` and the
critic's verdict, evidence table and *Other defects*. It finishes as the plan's §L says: a
pull request in `Packages/` and `Experiments/`, else a push to `main`. A finish builder of
Antigravity or oh-my-pi returns a command and the blocker `gh pr create for the caller`, or `gh pr
edit for the caller` where the pull request is open: run that command as step 7 of
`~/.claude/skills/build-part/SKILL.md` says. After a push to a repository with CI, background
`gh run watch <id> --exit-status -R <owner>/<repo> --interval 60`.

**Before the merge, each CodeRabbit comment has an answer**, as step 7 of
`~/.claude/skills/build-part/SKILL.md` says; for a pull request, its `gh pr checks` waiter takes
the place of `gh run watch`. Here you sort the comments yourself, and a comment you cannot sort
goes to the user. When the waiter returns, read each CI job that counts too. The pull request opens only at the
finish, so a comment that names a defect or a failed CI job that is the part's starts one fix round
after it, one for all of them: a new builder with `Round: fix`, your own check of the fix, as under
4, and a new finish. A CI job that fails after that fix, or a defect that CodeRabbit finds in its
review of it, goes to the user.

Write the state cell from the builder's report, or from the result of the command where you ran one:
`PR #NN in review`, or the reason of the failure. Add one line to the part's section:
`**The loop:**` the rounds, each decision, and each defect the critic found, with its class. For a
defect class that is not in the kind's checklist indexed in `~/.claude/skills/build-part/edges.md`,
write the checklist line and evidence entry and send them to the harness through a pull request, as
step 6 of `~/.claude/skills/build-part/SKILL.md` says.

## What this skill does not do

It does not merge, and it runs no advisor, no arbitrator and no second critic without the user.
It does not build a part of tier `build` or `decision`, and it does not change a part's tier: that
is `plan-parts` and the user.
