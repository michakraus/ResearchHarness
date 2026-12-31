# Git safety

`git` and `gh` run outside the sandbox, because a sandboxed `git` cannot write `.git` and a
sandboxed `gh` cannot read its token. So the sandbox does not limit them, and the checks of this page
do the work: the permission lists, the guard hooks, the worktrees, and the hooks and rulesets of
the repositories. Several sessions can work in one tree at the same time, so most of the checks
protect the work of one session from another. This page describes each check by the step of the
work that it guards.

## Why git needs its own checks

A git command can lose work that no file system limit sees: a reset drops commits, a sweep commits
another session's files under your message, a forced push replaces a branch on the remote. Most of
these commands are fine in one state of the repository and wrong in another. A permission rule
reads only the text, so the harness splits the work:

- **A permission rule** refuses or asks for a form that is wrong in every state, such as
  `git reset --hard` or `git push --force` ([Permissions](permissions.md#deny)).
- **A guard hook** runs code, and reads the state that the text does not show: the working
  directory, the branch, whether a worktree holds commits that no branch has
  ([Guard hooks](guard-hooks.md#the-git-write-check)).
- **A hook or a ruleset in the repository** checks what arrives, whatever the session did:
  the pre-push hook and the branch protection.

## Staging

**A commit takes the whole index.** A sweep stages every change of the tree, including the work of
another session in the same checkout. So the staging rules are:

- Stage the paths that you changed, by name. `git add -A`, `git add .`, `git add -u`,
  `git commit -a` and `git commit --amend` are denied; the [staging
  check](guard-hooks.md#the-staging-check) also refuses the sweeping forms that a pattern does not
  catch, such as a flag cluster.
- Read `git status --short` and `git diff --cached --name-only` before a commit, and leave alone
  what you did not write.
- `git stash` acts on everything that changed, and the stash list is shared by every worktree, so
  its sweeping forms are denied.

The guard catches the common spellings, also behind a prefix word such as `env` or `sudo` and
inside a compound command. The rest of the rule is an instruction.

## Worktrees

A worktree is a second checkout of a repository on its own branch. Each part of a plan, each
review and each new feature works in one, so the main checkout stays on `main` and two sessions do
not write the same files.

- **One place.** The `WorktreeCreate` hook, [`worktree.py`](guard-hooks.md#worktree-py), makes each
  worktree at `~/Research/.worktrees/<Repository>-<slug>`, from `origin/HEAD`, not from a local
  `main` that can lag. A worktree of a sub-agent gets the slug `agent-<hex>`, detached at
  `origin/HEAD`, and the agent makes its own branch.
- **No forced removal.** The `WorktreeRemove` hook removes a worktree without `--force`, so a
  worktree with changes stays. A forced `git worktree remove` asks you unless nothing can be lost
  ([the git write check](guard-hooks.md#the-git-write-check)).
- **No silent move out of the tree.** The directory check asks before the session moves out of
  the research tree, and before a worktree is removed.

A worktree goes after its branch merges: the nightly job `worktree-sweep` removes it once it is
clean, its `HEAD` is in `origin/HEAD` and it is unused for 12 hours
([`worktree.py`](guard-hooks.md#worktree-py)). The local branch stays until `git branch -d`.
[The research tree](../research-tree.md#temporary-work) names the place.

## Writes that depend on the state

[The git write check](guard-hooks.md#the-git-write-check) answers the forms that are right in one
state and wrong in another:

| command | the check |
|:--|:--|
| `git worktree remove --force` | passes when no `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` is inherited, the worktree is below `~/Research/.worktrees/`, a remote-tracking branch contains its `HEAD`, and no tracked file is changed; asks otherwise |
| `git [-C <dir>] cherry-pick` | asks outside a worktree or a checkout of your own organisations, or when `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` is inherited |
| `git [-C <dir>] merge` | passes in a worktree, on a non-default branch of an own-organisation checkout with a readable `refs/remotes/origin/HEAD`, or in an own-organisation checkout for `--abort` alone, an allowlisted `--ff-only`/`--no-edit` merge (`SAFE_MERGE_FLAGS`) or a merge of `origin/main` or `origin/master` alone with `-m <message>`; for a merge, a checkout of a GitLab group in the profile's `gitlab_org` list counts as one of an own organisation; asks otherwise or when `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` is inherited |
| `git [-C <dir>] apply` | passes in a worktree or an own-organisation checkout when no `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` is inherited and none of `-3`/`--3way`, `--index`, `--directory`, `--unsafe-paths`, `--build-fake-ancestor` or `--exec` (or an abbreviation or `=`-attached form, anywhere in the arguments) is passed; asks otherwise (option-shaped arguments after `--`, such as `git apply -- --index`, are lifted by `sandbox_lift.py` and asked by `git_writes.py`, so Antigravity prompts rather than denies through `git_kept`) |
| `git am` | always asks, even inside a worktree |
| `git push --force-with-lease` | refuses a lease push to the default branch, or one that names no branch; asks for a push to another organisation or when `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` is inherited; passes a lease push of a topic branch of your own organisation |

Other guards of git and `gh`:

- [The rm check](guard-hooks.md#the-rm-check) asks for a `git rm` outside a worktree, for a
  `git rm -f` inside one, or when `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` is inherited
  (after denying a relative removal with no `cwd`); it
  asks on `git merge` when `GIT_DIR`, `GIT_WORK_TREE` or
  `GIT_COMMON_DIR` is inherited (after denying a relative merge with no `cwd`), passes a
  `git merge` in a worktree or on a non-default branch of an own-organisation checkout with a
  readable `refs/remotes/origin/HEAD`, and otherwise asks except for `--abort` alone, a merge
  whose every option before `--` is in `SAFE_MERGE_FLAGS` and includes `--ff-only` or `--no-edit`,
  or a merge of `origin/main` or `origin/master` alone with `-m <message>`.
  A `git -C <dir>` resolves against `<dir>`.
- [The `gh pr create` check](guard-hooks.md#the-gh-pr-create-check) refuses a pull request that
  names no repository with `-R`, and asks for one outside your own organisations.
- [The `gh api` check](guard-hooks.md#the-gh-api-check) refuses a DELETE, passes a review, a
  comment, an edit of a pull request's title or body, or the update of its branch in your own
  organisations, and asks for most
  other writes, such as a merge or a `PATCH` of a ref.
- [The archive check](guard-hooks.md#the-archive-check) asks for a `git archive` that writes its
  file with `-o`.
- [The sandbox check](guard-hooks.md#the-sandbox-check) refuses the forms that fail in the sandbox
  with a misleading error: a `git` write nested in `$(…)` or after a `cd` to another directory, a
  `$?`, an absolute, `~`, `$` or `..` path argument to `git init`, `git clone`,
  `git worktree add` or `move` or `git bundle create`, and a `git init` or `git clone` inside a
  working tree.
- [The agentbox worktree check](guard-hooks.md#the-agentbox-worktree-check) refuses every
  `git worktree add`, `move` and `remove` under `agentbox`, and names `harness worktree add` or
  `harness worktree remove` instead.

## Pushes

A push is the step where a local mistake becomes public. The checks:

- **The permission lists** allow `git push origin <branch>`, deny a forced push, a mirror push and
  a lease push to `main` or `master`, and ask for a deletion on the remote.
- **The pre-push hook of a package** runs the full test suite on a push to `main` or `master`, and
  passes a push of another branch, which CI tests
  ([`pre-push`](../components/githooks.md#pre-push-and-pre-push-jl)). **Known issue (K133):** it
  tests the working tree, not the commit that it pushes.
- **The pre-push hook of the harness** runs the [leak checks](leaks.md) first, then the suite, on a
  `git clone --shared` of the pushed commit, so it tests what it pushes. A branch other than `main`
  gets only `harness leaks --commits`.
- **The ruleset of a repository.** [`harness ci-protection`](../harness-command.md#ci-protection)
  sets a ruleset on the default branch: no deletion, no non-fast-forward push, the required
  checks, strict, no merge while a review thread is unresolved, and, for organisation-owned
  packages and experiments, a merge queue. You, as the admin, can bypass
  it. It requires no approving review, because a required review by the only author is a review
  by oneself. It refuses to run while `verify-workflows.jl` fails.

## Merges

The merge of a pull request, `gh pr merge`, is an `ask` rule, so it always shows you a prompt. A
local `git merge` is allowed. The rule of who merges is in
[Review and pull requests](../agentic/review.md#who-merges): no agent merges a pull request that
its own session opened or pushed to, and `/merge-pr` refuses such a pull request too.

## The limits

- The checks read the command text with its quotes and the scripts of `sh -c`, `bash -c` and
  `eval`. A `git` whose subcommand a variable names, or that a script on standard input runs,
  passes them.
- The staging rules beyond the staging check, such as reading the index before a commit, are
  instructions only.
- The ruleset lets you, the admin, bypass it, so it does not stop a push that you make yourself.
