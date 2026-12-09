- **A known-issues entry cites a place in the code by its file and an anchor, not by a line.**
  The anchor is a text that occurs exactly once in the file, such as
  `` `hooks/guard/shell.py` `def readings(` ``, so a citation no longer goes stale when lines are
  added above it. The rule `known-issues` defines the form, every citation of the harness's own
  `KNOWN_ISSUES.md` takes it, and the `docs` part of `harness test` fails on an anchor that occurs
  zero times or more than once, on a cited file that git does not track, and on a remaining
  `file:line` citation of a tracked file.
