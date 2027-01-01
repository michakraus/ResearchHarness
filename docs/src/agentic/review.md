# Review and pull requests

A change ends in a pull request, and a pull request ends in a merge. Between the two, the change
gets a last check of its diff, a review by a context that did not write it, CI on its head, and
your decision. This page describes the steps from a finished branch to a merged pull request, the
agents of each step, and the rule of who merges.

## Before the pull request

A builder that has a PASS does not finish the pull request at once. It first runs
[`julia-branch-verifier`](../components/agents.md#julia-branch-verifier) on the branch of a Julia
repository. The dispatcher of `build-part` runs the same verifier once before the round-1 critics
too, so that a defect of the first design costs no round after the PASS. The verifier finds the
diff against the merge base and runs a pass of numbered points on the diff only, for example
correctness, type piracy and ambiguities with the
[dispatch delta](static-checks.md#what-a-change-adds-to-the-method-table), type instability,
avoidable allocations, stale comments, and history outside the changelog. In a Python
repository, [`python-branch-verifier`](../components/agents.md#python-branch-verifier) runs the
same kind of pass with the checks of the strict profile, the tests that the diff reaches,
`shellcheck`, `actionlint` and the text that the diff makes stale. Either verifier fixes what it
can, and returns three things:

- a verdict;
- the exact paths to stage, so that the builder commits nothing that it did not change;
- a block for the body of the pull request, with what the verifier checked.

A finding counts against the branch only when its source is in the changed lines, or when the
branch made it wrong. A finding that the branch does not cause is reported, not fixed, so the diff
holds the change and nothing else. A finding that the branch causes and the verifier cannot fix
stops the pull request until it is fixed and the verifier has run again.

The verifier does not run the suite: the loop ran it beside the critic. For a missing changelog
entry it names [`changelog-scribe`](../components/agents.md#changelog-scribe), which writes the
entry in the convention of the repository. In a repository with `changelog.d/`, `python-branch-verifier`
writes the missing fragment itself.

## The draft pull request

`build-part` opens the pull request as a draft before the critics of round 1 start, with a short body.
CI and CodeRabbit then read the head that the critics judge, and one fix round gets the findings of
all of them. In each round of each part with a pull request, every CI job of the head that counts must
pass. A macOS or Windows job that is no required check does not count, and the skill does not wait for
it; a required one, such as a job of `Metal.yml`, counts. A job that also fails on `main` is excused only when both runs show the same failing test or error. A job
that runs only for a pull request needs the run of the pull request: where none starts within 10
minutes of the push, the part waits for you, with the missing jobs in its state cell. The
skill reads the comments of CodeRabbit in each round too, and no critic gets one. A round does not
wait for CodeRabbit without end: 30 minutes after the last CI job that counts, or when CodeRabbit answers the
request with its limit, the round goes on and records that there was no review. A notice that
CodeRabbit is paused or skips a draft does not end the wait. A timer of the frontend's scheduler
wakes the skill at the end of each wait. In a frontend with no scheduler, each wait ends when the
critics, the suite and CI have returned.

Before each round the branch holds `origin/main`, so the critics and CI judge the change on the `main`
that it merges into. A builder resolves a conflict of that merge, and the critic of the next verify
round judges the resolution with the fix. After the PASS, the finish builder replaces the
body of the draft. When every CI job of the finished head that counts passes, the skill marks the pull request
ready with `gh pr ready`. A part outside your own organisations gets a draft only after your yes. A
part that commits to the default branch, or that ends in a merge request on GitLab, gets none.
`build-reviewed` opens no draft: its finish opens the pull request. A CI job that fails there, or a
comment of CodeRabbit that names a defect, starts one fix round; a failure after it goes to you.

## The text of a pull request

A pull request is read on GitHub, by a reader who does not have your machine. So its text:

- holds no local path, such as a path in your home directory or a task file;
- holds no closing keyword before an issue number, such as "fixes #12" or "closes #12", unless
  the part is to close that issue: the keyword closes the issue on the merge, even inside a
  sentence that denies it;
- holds the verifier's block, and the evidence of each clause.

`gh pr create` needs `-R <owner>/<repo>`: the [guard](../safeguards/guard-hooks.md#the-gh-pr-create-check)
refuses one that names no repository, and asks for one outside your own organisations.

## The review

A pull request that the loop opened has passed a blind critic already. A pull request from
elsewhere, or one that you want reviewed again, goes to the review agents:

| agent or command | does |
|:--|:--|
| [`julia-pr-reviewer`](../components/agents.md#julia-pr-reviewer) | reviews the pull request in a worktree at its head, measures each figure that it claims again, reads the CI jobs, and posts the review. It edits no code |
| [`julia-pr-shepherd`](../components/agents.md#julia-pr-shepherd) | has `julia-pr-reviewer` review, fixes the findings of severity `blocker`, `bug` and `correctness-risk`, pushes, and answers each finding in one comment. It makes one fix round and never merges |
| [`/review-pr`](../components/commands.md#review-pr) | starts the shepherd, or with `nofix` the reviewer, and waits for the CI runs of the push |

The review is blind in the same sense as the critic: the reviewer treats the author's description
of the change as a claim to check, not as a fact. The shepherd does not wait for CI. Its report
names the runs of its push, and its caller waits for them, because a sub-agent that waits for
minutes must write its whole context to the cache again.

### Comments of a review bot

Where CodeRabbit reviews the pull request, `build-part` answers each of its comments before the
merge. A comment that names a defect goes to the fix builder of the round, like a critic's blocking
defect. A comment on an earlier head counts only when it still holds on the head of the round. A
comment that is wrong, a matter of taste, or about a rounding or overflow case outside the range
that the spec states is rejected with the reason. An inline comment gets its answer in its
thread, `fixed in <sha>` or `rejected: <reason>`; the comments of a review body get one comment on
the pull request. A defect that CodeRabbit finds after the finish goes to you, not to another fix
round.

CodeRabbit limits its reviews per hour. `build-part` asks for one review per round, with the comment
`@coderabbitai review`, where the head has none, and once more when a limit has passed. A part that
CodeRabbit has never reviewed waits before the finish for one reset of the limit, 60 minutes at most.
`julia-pr-shepherd` asks for one review after its last push.

After its answer, `build-part` resolves the thread. The ruleset that
[`harness ci-protection`](../harness-command.md#ci-protection) writes blocks the merge while a
review thread is unresolved, on GitHub too. So a pull request with a thread that no agent has
answered does not merge until you answer or resolve it.

## Who merges

**No agent merges a pull request that its own session opened or pushed to.** A session that
writes a change, opens its pull request and merges it is a direct push to `main` with extra steps:
no second context has said yes. The line is authorship, not time: a sub-agent that the authoring
session spawned is on the author's side.

The harness holds the line in three places:

- **The permission settings** put `gh pr merge` on the `ask` list, so every merge by an agent
  shows you a prompt ([Permissions](../safeguards/permissions.md)).
- **The agents** of the loop never merge: the builders, the critics and the verifier. The
  shepherd never merges either. The reviewer may merge a pull request that it reviewed, once the
  required checks are green, only on your explicit go-ahead, and never one that the session that
  started it opened.
- **[`/merge-pr`](../components/commands.md#merge-pr)** is your explicit go-ahead to merge, and it
  still refuses a pull request that its session opened or pushed to. Otherwise it waits for the
  required checks, merges with `gh pr merge --merge --delete-branch`, removes the worktree and the
  local branch, and records the merge commit in the task file.

A session that only reviewed a pull request may merge it, once its required checks are green and
you have said so in that session. In most cases you merge yourself, on GitHub.

## After the merge

The nightly job `worktree-sweep` removes the worktree of the part, and the local branch goes with
`git branch -d` once the worktree is gone. The task file records the merge, and the part's state becomes
`merged`. A part that waits on this one starts only now, in a worktree from the new `main`. Parts
that only add lines to a shared `CHANGELOG.md` rebase
([The builder-critic loop](loop.md#several-parts-at-once)).
