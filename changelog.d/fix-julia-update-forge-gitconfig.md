- **The `julia-update` job reads `forge.gitconfig` on macOS.** `~/.gitconfig` includes it, and
  LibGit2 stops a git operation when it cannot read an included file, so every Pkg step that used
  git failed under the job's Seatbelt profile with `could not open ... forge.gitconfig: Operation
  not permitted`; a Kaimon app installed from a git branch then got no update at all. The profile
  now allows that one file; the token store `~/.config/research-harness/forge` stays closed.
