- **GitHub Merge Queue support in the canonical CI workflow, workflow verifier, and branch-protection
  rulesets.** The canonical `CI.yml` now triggers on `merge_group` and computes the same short test
  matrix for `merge_group` as for `pull_request` (matching `Downgrade.yml`'s `groups` job while
  keeping `Static checks` on `pull_request` only), so queued pull requests report every required
  status check without hanging. `verify-workflows.jl` verifies that `CI.yml` declares `merge_group`
  under `on:`, preventing `harness ci-protection --apply` from enabling a merge queue on a
  repository with an older workflow. `harness ci-protection` now appends GitHub's `merge_queue`
  rule (`MERGE`, `ALLGREEN`, 250-minute check response timeout) to `Packages/` and `Experiments/`
  rulesets while omitting it from the Harness repository itself, whose `changelog fragment` check
  runs on `pull_request` only. For extra workflows listed in `test/ci-groups.toml`'s `workflows`,
  `harness ci-protection` also fails closed when a workflow lacks an unconditional `merge_group`
  trigger or gates a job on `if: github.event_name == 'pull_request'`.
