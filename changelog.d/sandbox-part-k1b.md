- **On Linux, srt masks the forge tokens that `agentbox` exports, and no frontend reads the token
  store.** Each frontend's srt file leaves `~/.config/research-harness/forge` out of its `own`, so
  it denies the store's reads, and gains `credentials.envVars`: `AGENTBOX_GITHUB_TOKENS` masked for
  `github.com`, `api.github.com` and `uploads.github.com`, `GITLAB_TOKEN` for the store's other
  hosts, and `GIT_CONFIG_VALUE_0` to `_15` for `github.com` and those hosts, each kept only where
  `allowedDomains` covers it, else of mode `deny`; and `network.tlsTerminate`, whose
  `excludeDomains` holds every other allowed host without a port. Inside the box each variable
  holds a sentinel, which srt's proxy swaps for the token only in a request to the variable's
  hosts. `harness install` reads the store's host names from its directories and exits with
  status 2 on a store that it cannot list or a directory name that is no host name in lower case.
  srt also swaps a sentinel in a request body (K278), and Julia's `LibGit2` gets no token in the
  box (K279). On macOS the files are unchanged.
