- **The deny list that the guards of OpenCode, oh-my-pi and Antigravity share moves from
  `adapters/opencode/plugins/guard-paths.json` to `settings/guard-paths.json`.** It sits beside
  the settings template that `harness permissions` derives it from, and no longer inside one
  adapter that the other two read. Each reader takes the new path: the three adapters, the sandbox
  cases, the hook probe and `harness permissions`. The installed lists keep their paths, and their
  contents do not change: `plugins/guard-paths.json` in OpenCode's configuration directory,
  `extensions/guard-paths.json` in oh-my-pi's agent directory and `config/guard-paths.json` in
  Antigravity's. OpenCode's permission block gets the edit ask
  `{harness}/settings/guard-paths.json`, so OpenCode still asks before an edit of the list, as
  `{harness}/adapters/opencode/**` made it ask at the old path. A change of the list selects the
  three adapters' parts, their probe groups and `sandbox` in `harness test --changed`.
