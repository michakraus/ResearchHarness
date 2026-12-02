- **The path list now reads zsh's `^` negation, the dot options that the shell gets before the
  command, and a long glob word within the hook's time limit (K237, K238, K239).** In Antigravity,
  oh-my-pi and OpenCode, `setopt extendedglob; cat ^a.py` passed beside a `server.key`; a name that
  starts with a `^` outside quotes is now also checked as a `*`, while `grep '^foo'`, `HEAD^` and
  `a^b` stay literal. `cat *v` passed beside a `.env` when the frontend's shell let a wildcard
  match a leading dot before the command; the expansion against the file system now also reads
  `GLOBIGNORE` in the guard's environment, the files `$BASH_ENV`, `/etc/zshenv`, `~/.zshenv` and
  `$ZDOTDIR/.zshenv`, where a file that the guard cannot read counts as one that sets the option,
  zsh's `set -4`, and `GLOB_DOTS` in any case and with any underscores. A glob word of `$[` again
  and again took 2.4 s at 32 KiB and more than 170 s at 1 MiB; both tests now read a run of `*`
  as one, a glob name whose shortest match is longer than 255 characters needs no test, and a
  glob name that can match a name and is longer than 4096 characters refuses its word, so the
  path list refuses that word in 0.42 s at 1 MiB.
