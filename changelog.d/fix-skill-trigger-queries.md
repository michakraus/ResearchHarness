- **The queries of five skills carry their object in the triggering test.** `math-verify`,
  `julia-surgical-fix`, `julia-package-audit`, `julia-performance` and `plan-parts` had queries such
  as "check this identity", on which a session asks which identity and loads no skill, so
  `math-verify` scored 0 of 10 whatever its description said. Each query now holds a formula, a line
  of code, a finding or a path. A rate of these five skills does not compare with an earlier one.
- **`harness skill-triggers --apply` starts its sessions with `agentbox claude`.** The guard refuses
  the tool calls of a `claude` outside `agentbox`, so a session that read a file first was stopped.
- **`harness skill-triggers --apply` stops when a session cannot log in.** It prints the session's
  message and exits 2. Before, it ran every query twice and reported UNKNOWN without the cause.
