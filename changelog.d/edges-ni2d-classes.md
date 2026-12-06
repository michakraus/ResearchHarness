- **`edges.md` names an outcome class outside the decided set that no record names.** A builder
  counts every outcome class of a run against the classes that the spec decides and records each
  class outside them before round 1, so an unrecorded failure class cannot pass the critic.
- **`edges.md` names a branch verifier that rewrites wording the spec decides verbatim.** Its
  caller passes the decided phrases to the verifier as fixed text and runs the clause's grep
  again after the verifier, so a *Done when* clause does not fail at the finish.
