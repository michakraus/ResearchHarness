- **`julia-critic` gains Kaimon's `ping` (K270).** *A warm session for probes* tells a Julia loop
  agent to call `ping` first and to end the session's use for the round when it times out; the
  critic's tool list lacked the tool, so it could not follow that step.
