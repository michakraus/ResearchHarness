- **The path list now refuses a glob of wildcards alone whose expansion it cannot list, and reads
  zsh's `^` negation, the dot options that the shell gets before the command, and a long glob word
  within the hook's time limit (K237, K238, K239, and part of K236).** In Antigravity, oh-my-pi and
  OpenCode, `cd "$X" && cat *`, `cat *` in a missing directory, `$(printf c)d <dir> && cat *`,
  `source x.sh && cat *` and `cp -r <dir>/. . && cat *` passed, though the shell can read a
  `server.key` in each. Where the listing does not settle the expansion of a glob of wildcards
  alone, as `*` or `[a-z]*`, after a variable, an unplaced `cd`, a part whose command word is a
  substitution or a variable or that sources a file, an earlier part that can write, including a
  part with a command substitution in double quotes, one that sets `GIT_EXTERNAL_DIFF` or a
  `GIT_CONFIG` variable, and a part later in the same loop, or in a quoted glob that a program
  matches itself, the glob is now refused when it and a rule can match one name at all; `ls *`,
  `cat *.py`, `find . -name '*.py'`, `rg -g '*.md' x`, `cd sub && ls *` and
  `for f in *; do cp "$f" ../out/; done` still pass. This also refuses
  `npm run build && ls dist/*`, `git add x && ls *`, `echo "$(date)"; ls *`, `rm -rf build/*`
  where `build` does not exist, and `echo '*'`, beside a rule such as `**/*.key`; `cat $D/serv*`
  and `find <dir> -name 'serv*'` still pass (K236). `setopt extendedglob; cat ^a.py` and
  `cat s^x` passed beside a `server.key`; a name with a `^` outside quotes and outside a bracket
  expression is now also checked cut at that `^` and ended with a `*`, so `HEAD^` and `a^b` are
  checked as `HEAD*` and `a*`, while `grep '^foo'` stays literal. `cat *v` passed beside a
  `.env` when the frontend's shell let a wildcard match a leading dot before the command; both
  tests now also read `GLOBIGNORE` in the guard's environment, the files `$BASH_ENV`,
  `/etc/zshenv`, `~/.zshenv` and `$ZDOTDIR/.zshenv`, where a file that the guard cannot read counts
  as one that sets the option, zsh's `set -4`, and `GLOB_DOTS` in any case and with any
  underscores, quotes or backslashes, as `setopt 'glob'dots`, so `shopt -s dotglob; cat *v` is refused in a missing directory too. A glob word of
  `$[` again and again took 2.4 s at 32 KiB and more than 170 s at 1 MiB; both tests now read a
  run of `*` as one, a glob name whose shortest match is longer than 255 characters needs no test,
  and a glob name that can match a name and is longer than 4096 characters refuses its word, so
  the path list refuses that word in 0.42 s at 1 MiB.
