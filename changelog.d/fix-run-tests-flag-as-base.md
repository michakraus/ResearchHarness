- **`run-tests.jl <package> affected` and `select` refuse a base that starts with `-`.** The second
  word went to `git diff` as the base, so `affected --list` failed with git's own usage text, and
  another flag could change what `git diff` reports. Now such a word stops the run with exit 2 and
  one line that names it and says that `select` lists what `affected` would run.
  `run-tests-test.jl` checks both modes with `--list` and `-p`, and fails before the fix.
