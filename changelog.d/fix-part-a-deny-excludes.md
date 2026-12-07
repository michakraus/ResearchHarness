- **The copies of a tree leave out every name that the sandbox denies to read.** `copy_command`
  of `scripts/run-tests.jl`, through which `mutate.jl` and `pins.jl` copy, and the critic's copy in
  *A warm session for probes* of `skills/build-part/evidence.md` exclude `.env`, `.env.*`,
  `secrets`, `*.pem`, `*.key`, `id_rsa*` and `id_ed25519*` at any depth and in any case of their
  letters. A worktree that holds such a file, such as a `.pem` certificate below
  `docs/.CondaPkg/`, no longer stops the copy with rsync's exit 23. A new case of
  `harness test script_cases` maps each `Read(**/…)` entry of `settings/settings.proposal.json` to
  its name and fails when either copy holds a file of that name in lower or upper case.
