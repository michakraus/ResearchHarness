- **The sandbox allows writes to `~/Library/Caches/quarto`.** Quarto (1.11.9) runs on Deno, which
  creates that cache directory with `mkdir` at start. The sandbox refused the write, so every
  Quarto command, even `quarto --version`, failed in a session with `PermissionDenied: Operation
  not permitted (os error 1)`. The entry is in the `allowWrite` list of the settings template,
  the source for Claude Code, claudex, and the srt settings of every agentbox frontend (opencode,
  omp, antigravity), so the fix reaches all of them. `harness update --apply` picks it up.
