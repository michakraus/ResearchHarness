- **Claude Code's own sandbox allows the macOS trust service `com.apple.trustd.agent`, through
  `network.allowMachLookup` of the settings template.** Under `claudex`, Julia's `libcurl` and Go
  programs such as `gh` check a TLS certificate through this service on macOS, so without it `Pkg`
  could not update a registry or a dependency (`unable to get local issuer certificate`), and a
  nested `gh` failed with `x509: OSStatus -26276`. The `agentbox` files already allowed it.
