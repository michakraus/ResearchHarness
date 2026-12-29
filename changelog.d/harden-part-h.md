- **Upgrade the pinned `srt` sandbox runtime to `0.0.84` and add Dependabot tracking for the
  harness.** `sandbox/srt/package.json` and `sandbox/srt/package-lock.json` pin
  `@anthropic-ai/sandbox-runtime` `0.0.84` (keeping the `node-forge` `1.4.1` override and Node.js
  `22.12` minimum), so `harness setup` installs `0.0.84` with its upstream HTTP proxy and SOCKS
  MITM security fixes; `harness test setup` checks the `0.0.84` version and lockfile integrity, and
  the setup and dependency docs reflect `0.0.84`. `.github/dependabot.yml` tracks weekly updates
  for `npm` (`/sandbox/srt` and `/docs`), `uv` (`/`), `github-actions` (`/`), and `julia` (`/`
  ignoring the pinned `Aqua` dependency).
