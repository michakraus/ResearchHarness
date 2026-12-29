- **Remove `scripts/hostile.jl` and `scripts/hostile-test.jl` after the blind 20-PR trial declined
  adoption.** The replay across 20 merged Julia pull requests caught 0 of 34 serious edge-input
  findings (against the 40 % adoption threshold) while emitting 27–28 false-alarm `FAIL:` lines
  (3–4 distinct root causes). Removes the script, its test file, its `.github/workflows/julia.yml`
  matrix entry, and its `docs/src/components/scripts.md` section.
