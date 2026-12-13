- **OpenCode's `AGENTS.md` says what a refusal returns on OpenCode 2.4.6.** A command that a
  permission rule blocks returns the one line `Permission denied: shell`, which names no rule; the
  section *A refusal is expensive*, now *A refusal names no rule*, said it returned the whole
  matching rule list, about 6,000 tokens. A probe on 2.4.6 under `agentbox` gave the one line for
  a plain deny, a deny behind `cd . &&` and a deny under `--auto`.
- **K76 is narrowed.** In the source of OpenCode 2.4.6 a whole-tool deny keeps the tool out of
  the `execute` inventory too, so such a deny binds inside `execute`; what stays unmeasured is a
  rule with a narrower resource, or an `ask`, for a tool that `execute` calls.
