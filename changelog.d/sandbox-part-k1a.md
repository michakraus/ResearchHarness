- **`agentbox` passes the forge tokens to git and gh as variables.** It exports one entry of
  git's configuration per store file, at most 16: `http.https://<host>/<owner>/.extraHeader`, or
  the host alone for `default.store`, with `Authorization: Basic` and the base64 of the file's
  `<user>:<token>`, each owner's entry before its host's, so git sends an owner's token only to
  that owner's repositories. It exports the `github.com` tokens as `AGENTBOX_GITHUB_TOKENS`,
  `<owner>=<token>` items, and the gh wrapper takes its token from there in place of the store.
  It reads these entries of the store, and no others: each entry at the top of the store, hidden
  ones included, that is a directory or a link to one, and in each such directory whose name is a
  host name in lower case, each entry whose name ends in `.store`, hidden ones included: the
  store files.
  A file, a FIFO or a dangling link at the top of the store, an entry of a host directory whose
  name does not end in `.store`, and the entries of a directory in a host directory are not read
  and get no line. It skips a directory at the top whose name is no host name in lower case, and
  a store file that is no regular file, whose name or first line has another form, or whose token
  holds a character outside `[A-Za-z0-9_.-]`, with one line on stderr that names it. It exports
  these variables before it starts the worktree broker, so the git that the broker runs inherits
  them. On macOS the token store stays readable inside the box.
