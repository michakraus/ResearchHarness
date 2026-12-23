- **`harness clone` and `harness repos` cover `Latex/`, `Formal/` and the repositories of
  `Reports/`.** The repository table refused these keys, so a second machine needed a `git clone` by
  hand for each, and a paper does not build without the shared preamble in `Latex/`. `latex` and
  `formal` are fixed repositories and `reports` is a group: add them to `repositories.toml`. Without
  a selection, `clone`, `repos status` and `repos pull` take them too; `repos push` and `repos sync`
  still take `packages` and `experiments`. The fixed repositories are a list of their own in
  `repos.py`, so `harness wiki-lint-hook` installs its hook into the same four repositories as
  before.
