- **The guard's refusal messages, four agent definitions and the docs name the measured failure of
  a sandboxed `gh`: it cannot read its token and stops with `gh auth login`.** With the trust
  service allowed in Claude Code's sandbox, a nested `gh` under `claudex` no longer reaches a TLS
  check: the sandbox hides `~/.config/gh/hosts.yml` and the token store, and `gh` exits 4. The
  texts named `x509: OSStatus -26276` or a network failure, which no longer occur there.
