- **oh-my-pi's guard refuses an in-place shell edit such as `sed -i` or `perl -pi`, as OpenCode's
  does.** `OMP-DELTA.md` tells the model never to use `sed -i`, but only the `bash.patterns` glob
  `sed -i *` and the write check stood in its way, and the write check passes a target in a scratch
  directory, and one outside a git working tree with no source suffix.
- **Under `agentbox`, OpenCode's guard runs the GPU shell check too.** Its shell there has no GPU
  either, so a shell `julia` run that names a GPU package is refused. The reason names the Kaimon
  route in the frontend's own tool form: `kaimon_start_session` and `kaimon_ex` for OpenCode,
  `mcp__kaimon_start_session` and `mcp__kaimon_ex` for oh-my-pi. Claude Code and Antigravity do not
  run the check.
- **oh-my-pi asks for `kill *` and `pkill *`, and for an edit of the harness's `adapters/omp/**`,
  as OpenCode asks for those commands and for `adapters/opencode/**`.** The two commands are
  `prompt` patterns of `harness.yml` after the template's asks, from one list in
  `lib/harness/frontends.py` that both adapters read; the edit is in the `ask` list of
  `guard-paths.json`, which the guard extension turns into a refusal that tells the model to ask
  the user.
- **oh-my-pi's guard reads an optional local path list, `guard-paths.json` in its agent
  directory, as OpenCode's reads the one in `$OPENCODE_CONFIG_DIR`.** The agent directory is
  `$PI_CODING_AGENT_DIR`, else `~/.omp/agent`. The list adds a `deny` and an `allow`; one that is
  present and cannot be used refuses every call. The shared deny list stays at
  `adapters/opencode/plugins/guard-paths.json`: `harness permissions` writes it there, and the
  oh-my-pi and Antigravity adapters, the sandbox cases and the probe read it from that path.
