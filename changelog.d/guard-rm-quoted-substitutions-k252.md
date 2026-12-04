- **The rm check reads a command substitution inside double quotes, in an expanded heredoc and in
  the script of `sh -c`, `eval` or `trap` (K252, K256).** `echo "$(rm -rf ~/Research)"`,
  ``x="`rm -rf ~/Research`"``, `sh -c 'echo "$(rm -rf ~/Research)"'` and a heredoc whose
  delimiter holds no quote with `$(rm -rf ~/Research)` in its body passed the guard of every
  frontend; they are now refused. The check reads the body of each substitution, quoted or not, in
  every directory that a part of the command reaches, so `echo "$(rm -rf build)"; cd ~` and
  `echo $(rm -rf build); cd ~` are refused too. It reads such bodies up to 256 KiB for a call, and
  asks past that.
- **The keyword pre-filter of every check decodes nested ANSI-C quotes, up to three levels
  (K257).** `bash -c $'echo "$($\'\\x72m\' -rf ~/Research)"'` passed the rm check of every
  frontend, because the pre-filter decoded only the outer `$'…'` and found no `rm`. It is now
  refused.
- **The path list reads an entry of the directory stack, `~N`, `~+N` or `~-N`, as a directory that
  it cannot know (K253).** In Antigravity, oh-my-pi and OpenCode, `cd <dir>; cat ~0/serv*` passed
  beside a `server.key` in `<dir>`; such a glob now gets the full test.
