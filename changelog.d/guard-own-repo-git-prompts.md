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
  reopens or retargets a pull request still asks, and so does one in a command that is not plain
  text, such as `-f body=$B` or a title with a character outside ASCII, or one that `gh` does not
  lead, as in `sh -c` or behind `xargs`: write such a body to a file and pass `-F body=@<path>`.
  A call with `--input <path>` passes only as the whole command.
- **A `gh api` call whose `--input` path starts with `~` or `=` asks.** The shell expands such a word,
  so the check could read another file than `gh` does. This holds for a GraphQL call too.
- **A remote URL with a `?`, `#` or `\` before an `@` no longer counts as an own GitHub repository.**
  Such a character can end the host, so `https://<other host>?@github.com/<org>/<repo>` could name
  another host. With such an `origin`, a lease push asks, and so do a merge, a cherry-pick and a
  patch outside a worktree.
