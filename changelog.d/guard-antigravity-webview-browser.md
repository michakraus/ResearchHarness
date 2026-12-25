- **The guard answers `allow` on a pass for Antigravity's `webview_browser`.** The built-in
  browser tool has no tool-level "Always Allow" grant in the app, where Browser Actuation Rules
  (`execute_url`, `download_url`) govern its domains and downloads, so the guard's `ask` prompted
  on every browser step. `webview_browser` joins `WEB_TOOLS`, so the web, token and path checks
  still read its arguments and refuse a call that carries an identity, a token or a denied path.
