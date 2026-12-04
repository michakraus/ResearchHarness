- **A chain of `cd` or `pushd` into distinct names costs the guard a time linear in its length
  (K259).** The rm check compared two directories of the same depth by the full text of each
  path, and the git checks built the text of the directory again after each move, so a chain of
  `cd d0; cd d1; …` took a time quadratic in its length: 5,000 `cd`s took 2.5 s in the rm check
  alone, and 1 MiB of `pushd d0; pushd d1; …` gave no answer in 45 s. `Place.same` now reads the
  names of two paths from the last one up, and the git checks join the moves since the last
  `git` call in one step. The full guard takes about 2 s for 1 MiB of such a chain. A chain with
  a `git` call or a file write after each `cd` still takes a time quadratic in its length (K266,
  K267).
