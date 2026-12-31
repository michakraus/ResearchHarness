- **A local `git merge` in a checkout of an own GitLab group passes without a prompt.** The new
  optional profile key `gitlab_org` lists the groups, each as `<host>/<group>`, and a group includes
  its subgroups. The merge check read only GitHub organisations, so it asked for
  `git merge --no-edit origin/main` on the default branch of every GitLab checkout. The list counts
  for a merge only: a cherry-pick, a patch and a lease push in such a checkout still ask. Without
  the key, nothing changes.
- **A merge of `origin/main` or `origin/master` with `-m <message>` passes in an own repository.** A
  message only replaces the default one, so the merge is as plain as one with `--no-edit`. A merge
  of any other ref with a message still asks on a default branch.
- **`gh api -X PATCH repos/<owner>/<repo>/pulls/<n>` passes in an own organisation when `title` and
  `body` are its only fields.** `gh pr edit` is allowed but can fail on a GitHub error about classic
  projects, and the REST call that an agent makes instead asked each time. A PATCH that closes,
  reopens or retargets a pull request still asks.
