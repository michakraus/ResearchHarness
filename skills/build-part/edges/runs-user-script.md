# A step that runs a user's script

Short triggers for round-1 probing and planning. Search `runs-user-script-evidence.md` by ID for
full mechanisms and remedies.

- [US-01] `Module()` lacks `include` and `eval` for scripts that include helpers or use `@eval`
- [US-02] Nested `include` wraps exceptions in multiple `LoadError` layers, hiding `InterruptException`
- [US-03] Keyword argument never passed by callers, layout tuned only for default
- [US-04] Subprocess output pattern broken by `--color=yes` ANSI codes on CI
- [US-05] Parallel worker hand-off preserves diff order instead of stated selection order
- [US-06] Scratch directory named only by timestamp collides across concurrent runs; use `mktempdir`
- [US-07] Detached child session survives parent `SIGTERM`/`SIGHUP`; forward signals to process group
- [US-08] Checking killed child immediately races with unreaped zombie on macOS; bound-wait for reap
- [US-09] Reading `Process` PID after yielding call throws `ESRCH` on fast-exiting child
- [US-10] Parsing tool error marker (`──`) fails on wide spans; split on ` ── ` and test both forms
- [US-11] Signal handler raising during `subprocess.run` sends `SIGKILL`, leaving `git` `index.lock`
- [US-12] Ported shell check raises uncaught `OSError` when binary is missing or non-executable
- [US-13] Subprocess `text=True` crashes with `UnicodeDecodeError` on non-UTF-8 child bytes; use `errors="replace"`
- [US-14] Command calling `Path.cwd()` crashes with `FileNotFoundError` in removed working directory
- [US-15] `TimeoutExpired` drops partial child `stderr` (bytes or `None`) before raising error
- [US-16] CI stub written at real interpreter path before real steps masks rendered units
- [US-17] CI step piping into `tee` without `shell: bash` (`pipefail`) masks check failure
- [US-18] Timeout on wrapper (`srt … -- git …`) kills only wrapper, leaving child running; kill group
- [US-19] Positional git argument starting with `-` parsed as option (`-f`, `-m`, `--force`); refuse
- [US-20] Re-entrant stop signal guard uses `SIG_IGN` (leaks via `exec`) or misses timeout; mask in stop
