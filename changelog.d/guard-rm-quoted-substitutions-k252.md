- **The rm check reads a command substitution inside double quotes and in an expanded heredoc
  (K252).** `echo "$(rm -rf ~/Research)"`, ``x="`rm -rf ~/Research`"`` and a heredoc whose
  delimiter holds no quote with `$(rm -rf ~/Research)` in its body passed the guard of every
  frontend; they are now refused. The check reads the body of each substitution, quoted or not, in
  every directory that a part of the command reaches, so `echo "$(rm -rf build)"; cd ~` and
  `echo $(rm -rf build); cd ~` are refused too. It reads such bodies up to 256 KiB for a call, and
  asks past that.
