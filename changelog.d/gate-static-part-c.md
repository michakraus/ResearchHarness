- **`gate.jl` runs the static checks of a branch, so they fail before the pull request opens.** The new
  step `static` runs the stages `changelog` and `tense` of `check.jl`, which blocked only in CI, and
  the ast-grep rules, which ran only at a commit. A hit of severity `error` on a line that the
  branch adds fails the step. Where ast-grep gives no verdict, the step gives none, and a missing
  `ast-grep` is no pass.
- **`gate.jl` runs the doctests.** Its header said that the step `tests` ran them, and no step did. The
  new step `doctests` runs the group where the branch changes `src/`, `ext/`, `docs/` or `README.md`.
- **`gate.jl` runs its cheap steps first, and `--quick` runs only those**: `static`, `format`,
  `dispatch` and `doctests`. `--quick` takes no `--named` list.
- **`build-part` runs the quick gate before the critics of each round of a Julia part.** A failed step
  goes back to the builder that reported last, no critic starts, and the round does not count.
- **The step `format` of `gate.jl` reads the file list of CI**: the `.jl` files of `<base>...HEAD`, with
  a renamed file under its new path. A file that a branch renamed and edited was not checked.
- **The step `format` of `gate.jl` fails for a `.jl` file that does not parse**, as the stage of CI
  does, and names the file and the error. Such a file passed the step.
