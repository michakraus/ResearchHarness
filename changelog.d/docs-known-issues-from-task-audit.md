- **`KNOWN_ISSUES.md` records three defects that task files held: K281, K282 and K283.** K281: the
  install's "behind origin/main" warning tells a pinned checkout to `git pull`. K282:
  `harness install --apply` leaves the update job's copy of `julia-update.jl` stale. K283: the
  registry hook's remedy does not end its warning while an older Julia writes `General.tar.gz`.
- **`core.md` reads "not a build's" and "a run's" in its sentence on pipes.** The sentence stands
  after a paragraph about zsh, so "the build" and "the run" named nothing.
