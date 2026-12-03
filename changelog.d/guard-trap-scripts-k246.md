- **The guard reads the script of a `trap` as a script in all its checks, and the path list reads
  a leading `~+` as `$PWD` and `~-` as `$OLDPWD` (K246, K251).** The guard of Claude Code passed
  `trap 'rm -rf ~/Research' EXIT`, which removes `~/Research` when the shell exits; the rm check
  and the other checks now read the script of a `trap`, after its options, as they read the script
  of `sh -c` and `eval`, so it is refused. `trap - EXIT` and `trap EXIT` hold no script. In
  Antigravity, oh-my-pi and OpenCode, `cd <dir>; cat ~+/serv*` and `cd <dir>; cd /; cat ~-/serv*`
  passed beside a `server.key` in `<dir>`; such a glob now gets the full test.
- **The rm check reads a command substitution inside double quotes and in an expanded heredoc
  (K252).** `echo "$(rm -rf ~/Research)"`, ``x="`rm -rf ~/Research`"`` and a heredoc whose
  delimiter holds no quote with `$(rm -rf ~/Research)` in its body passed the guard of every
  frontend; they are now refused. The check reads the body of each substitution, quoted or not, in
  every directory that a part of the command reaches, so `echo "$(rm -rf build)"; cd ~` and
  `echo $(rm -rf build); cd ~` are refused too.
