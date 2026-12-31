- **The update of a pull request's branch in an own organisation runs without a dialog.** The
  `gh api` check passes a PUT of `pulls/<n>/update-branch` and a POST of
  `actions/runs/<id>/force-cancel` in a repository of an own organisation, as the `allow` rules pass
  `gh pr update-branch` and `gh run cancel`, and a POST of `markdown`, which stores nothing. The
  settings template allows `gh pr ready` and `gh pr reopen` when a `-R` or `--repo` after the number
  names an own organisation, and asks when the call names a second repository after the number, or a
  URL. A merge, a PATCH that closes, reopens or retargets a pull request, the dismissal of a
  review, and an update or a force-cancel in a repository outside the own organisations still ask.
