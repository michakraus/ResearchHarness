- **`agentbox` passes the forge tokens to git and gh as variables.** It exports one entry of
  git's configuration per store file, at most 16: `http.https://<host>/<owner>/.extraHeader`, or
  the host alone for `default.store`, with `Authorization: Basic` and the base64 of the file's
  `<user>:<token>`, each owner's entry before its host's, so git sends an owner's token only to
  that owner's repositories. It exports the `github.com` tokens as `AGENTBOX_GITHUB_TOKENS`,
  `<owner>=<token>` items, and the gh wrapper takes its token from there in place of the store.
  It skips a store file whose name or first line has another form, or whose token holds a
  character outside `[A-Za-z0-9_.-]`, with one line on stderr that names the file. It exports
  these variables before it starts the worktree broker, so the git that the broker runs inherits
  them. The token store stays readable inside the box.
