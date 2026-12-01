- **`edges.md` names the `[compat]` bump of a dependency whose docstrings the manual renders.**
  The new version's docstrings can carry `@ref` links that the manual cannot resolve, which fails
  the docs build while the suite stays green. A builder runs the docs build on such a head and
  links to the owner's manual through `InterLinks` and an explicit `ExternalFallbacks` entry.
