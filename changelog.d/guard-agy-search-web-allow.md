- **The guard answers `allow` on a pass for Antigravity's `search_web`.** The app has no "Always
  Allow" grant for the web search, so the guard's `ask` prompted on every search, and Claude Code's
  template already allows `WebSearch`. The web check still reads the query and refuses one that
  carries an identity or a token. `read_url_content` keeps `ask`, so the app's `read_url(<host>)`
  grants still decide which hosts a fetch reaches.
