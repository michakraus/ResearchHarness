- **`agentbox omp` starts on Linux where oh-my-pi has no settings file yet.** srt mounts
  `/dev/null` on the missing `~/.omp/agent/config.yml`, which its settings deny to writes, and
  oh-my-pi stopped with `EACCES` on it. With `omp` chosen, `harness setup` on Linux creates the
  file as `{}`, which holds no setting, and `harness doctor` reports a missing one (K226).
- **`agentbox` finds OpenCode's program in `~/.opencode/bin`.** The read limit of the srt settings
  hid the directory where OpenCode's installer puts it on Linux, so srt found no program. K230
  records that srt still mounts `~/.local` read-only over OpenCode's data directory on Linux, so
  `agentbox opencode` stops there, and that the caches of Claude Code and RTK are read-only.
