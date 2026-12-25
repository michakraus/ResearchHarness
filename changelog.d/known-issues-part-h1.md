- **Remove `KNOWN_ISSUES.md` and gate the checkout anchor check in `lib/harness/docs.py`.**
  Open defects move from the root `KNOWN_ISSUES.md` file to GitHub issues so parallel pull
  requests do not collide on a single file. `lib/harness/docs.py` keeps `citation_problems` and
  all of its fixture unit cases intact while gating the checkout read on `KNOWN_ISSUES.is_file()`
  via `checkout_known_issues_cases`, with unit tests covering both the absent and present paths.
