- **The path list now refuses a denied path that a brace expansion, a zsh pattern, a quoted command
  substitution, a parameter expansion or a glob reaches (K231, K232, K233, K234, K235).** In
  Antigravity, oh-my-pi and OpenCode, `cat {x,.env}`, `cat .e{n,}v`, `cat .env~x`, `cat .en(v|)`,
  `echo "$(cat .env)"`, ``rsync --exclude=`cat .env` a b``, `cat ${x:-.env}`, `cat .e*` and
  `cat .en?` passed, though the shell reads `.env` in each, and so did `cat *` and `cat serv*` beside
  a `server.key`. A word is now checked with each item of its brace expansion, nested braces and
  sequences included, and of its zsh and `extglob` groups, with a `*` for an `extglob` group that
  repeats or negates and for zsh's `a#`, so that `cat .e!(x)v` and `cat .e#nv` are refused too,
  each also cut at a `~` after its first character, and with each parameter expansion
  `${x<op>word}` of the operators `:-`, `-`, `:=`, `=`, `:+`, `+`, `:?` and `?` replaced by its
  word; the text of each `$(…)` and backquote, also inside double quotes, in a here-string and in a
  heredoc whose delimiter holds no quote, and the script of each `sh -c` and `eval`, is read as a
  command of its own, and a `<<` inside `((…))`, `$((…))` or `$[…]` opens no heredoc. A glob is
  refused when it can match a denied name with one of its literal characters at a literal
  character of the rule, in any directory, so also when a program matches it itself, as in
  `find <dir> -name '.e*'`. It is also expanded against the file system, in the working directory
  and in each directory that a `cd` of the command names, by listing directories only, and each
  path that it gives meets the list, so `cat *` is refused beside a `server.key`; the listing adds
  refusals and removes none (K236 names what it cannot list). A word whose
  expansion is too large is checked as a path that the call reads below, and as globs that match
  each of its items, so `cat {.env,{1..300}}` is refused beside a `.env`. `ls *`, `cat *.py`,
  `rm -rf build/*`, `echo {a,b}`, `echo '$(cat .env)'`, `rsync --exclude={.git,.env}`,
  `for i in {1..1000}` and `echo {a..z}{a..z}` still pass the path list. A line of 200
  glob words takes under 50 ms, as the textual test of a glob is cached per rule and directory
  (K239 names a long glob word).
