- **Bound nested `runtests.jl` scanning in `scripts/test-layout.jl`.** `layout` now tracks
  canonical `realpath` runner paths to detect cyclic nested `runtests.jl` includes, scan shared or
  symlinked runners only once, and enforce limits of 128 runner files and 4 MiB of total runner
  source bytes. When a cycle or limit triggers, `layout` returns a `scan_error` that
  `violations`, `order_violations`, and `githooks/verify-workflows.jl` report under `[D2]` without
  printing grouped checks, and `scripts/test-census.jl` marks the repository as `(scan incomplete)`.
