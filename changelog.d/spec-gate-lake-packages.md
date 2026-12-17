- **`spec-validate.py --repo`, and so `spec-gate.py`, runs the premises of a Lake project without
  a fetch.** The base that `git archive` exports had no `.lake/packages`, so the first
  `lake env lean` premise made Lake fetch every package; the sandbox refused it, and the gate on a
  Mathlib project's plan hung past 300 s. The validator links the main checkout's packages directory into the
  export when the base's `lean-toolchain` and the revisions of its `lake-manifest.json` match it,
  and runs `lake build` there before the premises, because `lake env lean` builds no module of the
  base; on a Mathlib project of 35 modules the build takes 22 s, and the gate on four parts 82 s. Where they do not match, no premise runs and the part is
  `UNMEASURED lake`, with a `lake:` line that names the reason. A failed build is a rule-9 error;
  a build past 300 s is unmeasured, and its whole process group is killed, so no `lean` worker
  goes on writing through the link into the main checkout's packages.
