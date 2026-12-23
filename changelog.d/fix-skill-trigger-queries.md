- **The queries of five skills carry their object in the triggering test.** `math-verify`,
  `julia-surgical-fix`, `julia-package-audit`, `julia-performance` and `plan-parts` had queries such
  as "check this identity". On the ten `load` queries of `math-verify`, every session asked for the
  missing object and loaded no skill, so its 0 of 10 measured the queries, not the description. Each
  query now holds a formula, a line of code, a finding or a path. A rate of these five skills does
  not compare with an earlier one.
- **`harness skill-triggers --apply` starts its sessions with `agentbox claude`.** The guard refuses
  the tool calls of a `claude` outside `agentbox`, so a session that read a file first was stopped.
  A timeout or a Ctrl-C stops the whole session, also the `claude` behind `agentbox`.
- **`harness skill-triggers --apply` stops when a session cannot log in or `agentbox` refuses to
  start it.** It prints the message and exits 2. Before, a run without a login sent every query
  twice and reported UNKNOWN without the cause.
