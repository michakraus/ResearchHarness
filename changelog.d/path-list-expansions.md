- **The path list now refuses a denied path that a brace expansion, a zsh pattern, a quoted command
  substitution or a glob reaches (K231, K232, K233).** In Antigravity, oh-my-pi and OpenCode,
  `cat {x,.env}`, `cat .e{n,}v`, `cat .env~x`, `cat .en(v|)`, `echo "$(cat .env)"`,
  ``rsync --exclude=`cat .env` a b``, `cat .e*` and `cat .en?` passed, though the shell reads
  `.env` in each. A word is now checked with each item of its brace expansion, nested braces and
  sequences included, and of its zsh and `extglob` groups, with a `*` for an `extglob` group that
  repeats or negates and for zsh's `a#`, so that `cat .e!(x)v` and `cat .e#nv` are refused too,
  each also cut at a `~` after its first character; the text of each `$(…)` and backquote, also
  inside double quotes, in a here-string and in a heredoc whose delimiter holds no quote, and the
  script of each `sh -c` and `eval`, is read as a command of its own; and a glob is refused when it can match a denied name with one of its literal
  characters at a literal character of the rule. A word whose expansion is too large is checked as
  a path that the call reads below. `ls *`, `cat *.py`, `rm -rf build/*`, `echo {a,b}`,
  `echo '$(cat .env)'` and `rsync --exclude={.git,.env}` still pass the path list; a glob of
  wildcards only, such as `cat *` beside a `server.key`, still passes (K234).
