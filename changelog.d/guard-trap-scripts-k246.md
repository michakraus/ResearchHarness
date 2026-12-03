- **The guard reads the script of a `trap` as a script in all its checks, and the path list reads
  a leading `~+` as `$PWD` and `~-` as `$OLDPWD` (K246, K251).** The guard of Claude Code passed
  `trap 'rm -rf ~/Research' EXIT`, which removes `~/Research` when the shell exits; the rm check
  and the other checks now read the script of a `trap`, after its options, as they read the script
  of `sh -c` and `eval`, so it is refused. `trap - EXIT` and `trap EXIT` hold no script. In
  Antigravity, oh-my-pi and OpenCode, `cd <dir>; cat ~+/serv*` and `cd <dir>; cd /; cat ~-/serv*`
  passed beside a `server.key` in `<dir>`; such a glob now gets the full test.
