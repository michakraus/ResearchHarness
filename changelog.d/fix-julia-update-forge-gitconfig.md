- **The `julia-update` job and the Kaimon server read `forge.gitconfig` on macOS.** `~/.gitconfig`
  includes it, and git and LibGit2 stop when they cannot read an included file, so every Pkg step
  of the nightly that used git failed under the job's Seatbelt profile with `could not open ...
  forge.gitconfig: Operation not permitted`; a Kaimon app installed from a git branch then got no
  update at all. A git call in a Kaimon session met the same profile rule. Both profiles now allow
  that one file; the token store `~/.config/research-harness/forge` stays closed.
