- **`test-layout.jl` has an advisory `--check-order` flag that checks alphabetical test ordering
  per group.** Within each group of `TESTS` (parallel form) and each `if "<group>" in GROUPS` block
  (serial form), `--check-order` verifies that normalised forward-slash relative paths are sorted in
  standard UTF-8 code point order (`<=`), emitting `<repo>: [order] ...` lines and exiting 1 when a
  group is unsorted. Groups are checked independently, 0- and 1-entry groups pass, duplicate paths
  do not crash the check, and plain `--check` stays non-blocking on entry order so existing unsorted
  repositories do not break.
