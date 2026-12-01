- **The path list no longer refuses an exclusion pattern such as `.env` or an awk pattern in Antigravity.**
  It read every word of a command as a path, so `rsync … --exclude=.env …` matched `**/.env` and was
  refused, 17 times in two days of critic runs; a word `--exclude=<pattern>` or
  `--exclude-dir=<pattern>` before a `--`, in a part that `rsync`, `tar`, `grep` or `du` runs, is
  now checked whole and cut at its first `,` and `#`, where the first word of a brace expansion and
  a pattern of zsh's `extendedglob` end, as the file `./--exclude=<pattern>` that an option before
  it could open, and not by its parts, in every frontend. The bare form `--exclude <pattern>` stays
  a word, since a bare `--exclude` can be the argument of the option before it.
  Antigravity's table cut a glob word such as awk's `/^## \[Unreleased\]/` to `/` and refused it as a
  read below `/`; it now reads a glob as oh-my-pi's table does, by the names that its glob segment
  matches.
