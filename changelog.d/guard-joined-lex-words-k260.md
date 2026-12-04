- **The keyword pre-filter of every check decodes an ANSI-C quote that one level of quotes or
  backslashes hides in the command text (K260).** `bash -c "\$'\\x72m' -rf ~/Research"`,
  `bash -c '$'"'"'\x72m'"'"' -rf ~/Research'` and `eval "\$'\\162m' -rf ~/Research"` passed the
  rm check of every frontend, because the pre-filter decoded only the `$'…'` of the text as
  written, where the `$'` is escaped or quoted. It now also decodes the words as the shell reads
  them, which hold the script that `bash -c` or `eval` runs; these commands are now refused.
