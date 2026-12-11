- **`check.jl range` gains a blocking `format` stage, and the `static` job of `CI.yml` installs
  JuliaFormatter for it.** Each `.jl` file that a pull request adds or changes must be formatted
  to the repository's `.JuliaFormatter.toml`, so CI enforces what the `pre-commit` hook checks on
  the staged files, also for a commit made without the hooks installed.
