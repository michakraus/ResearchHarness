- **The sandbox allows writes to the cache and the data directory of Quarto**,
  `~/Library/Caches/quarto` and `~/Library/Application Support/quarto`. Quarto (1.11.9) runs on
  Deno, which creates the cache directory with `mkdir` at start. The sandbox refused the write, so
  every Quarto command that starts Deno, even `quarto --help`, failed in a session with
  `PermissionDenied: Operation not permitted (os error 1)`. Only `quarto --version` and
  `quarto --paths` passed, because the shell launcher answers them without Deno. The data
  directory holds the tools that `quarto install` adds, such as a headless Chromium and veraPDF,
  and the records of `quarto publish`. Both entries are in the `allowWrite` list of the settings
  template, the source for Claude Code, claudex, and the srt settings of every agentbox frontend
  (opencode, omp, antigravity); the srt read allowlist of `sandbox/policy.toml` names the data
  directory too, so the fix reaches all of them. `harness update --apply` picks it up.
