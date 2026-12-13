- **K277 leaves `KNOWN_ISSUES.md`: `agentbox omp` starts on Linux with oh-my-pi 19.6.0.** Its
  session lock no longer opens a Unix socket, which srt's seccomp filter refuses. On the Spark,
  `agentbox omp -p "Reply OK" --model gwdg/glm-5.3` answers `OK`, and so does the same command on
  macOS. No harness code changes.
