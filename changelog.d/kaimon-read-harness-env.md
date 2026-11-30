- **The Kaimon server and its sessions read the harness's Julia environment,
  `~/.local/share/research-harness/julia`.** Under the Seatbelt profile of `sandbox/daemon.toml`,
  every harness script that a session ran, such as `run-tests.jl` in a premise of
  `spec-validate.py --devices metal`, failed at its first `using` with `Operation not permitted`,
  because Julia's code loading reads the `Project.toml` of each environment in `LOAD_PATH`. The
  job reads the environment and does not write it. Run `harness setup` with the component `jobs`
  to render the profile again and reload the server; the reload ends every running session.
