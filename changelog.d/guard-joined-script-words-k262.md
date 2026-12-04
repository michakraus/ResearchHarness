- **The keyword pre-filter of every check decodes an ANSI-C quote that up to three levels of
  quotes or backslashes hide in the command text (K262).**
  `bash -c "bash -c \"\\\$'\\\\x72m' -rf ~/Research\""`, `eval "eval \"…\""`, `sh -c 'eval "…"'`
  and `trap "bash -c \"…\"" EXIT` passed the rm check of every frontend, because the pre-filter
  removed only one level of quotes before it decoded `$'…'`. It now reads the words as the shell
  reads them again at each level, as each shell that runs a script inside a script does; these
  commands are now refused.
