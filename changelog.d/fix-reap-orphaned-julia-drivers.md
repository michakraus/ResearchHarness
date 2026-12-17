- **`run-tests.jl` leaves no test process behind when a caller ends it.** Each julia that it
  starts leads a process group of its own, beside a watchdog that sends SIGKILL to the group
  10 s after `run-tests.jl` ends. Before, a timeout that ended `run-tests.jl` left its test
  process running: a julia that gets SIGTERM inside a test run can hang in its exit, and one that
  gets no signal runs on. Such processes were re-parented to `launchd` and stayed for hours, about
  70 of them on one machine in one day. A cold run of `mutate.jl` that passes its time limit now
  ends its test process through this watchdog, up to 11 s after the kill.
