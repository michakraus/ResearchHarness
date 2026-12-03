- **`mutate.jl` compiles each copy of the package into a depot of its own, so parallel runs no
  longer invent kills.** With `--warm --jobs <n>`, the cold runs, the workers and the coverage runs
  of copies of one package compiled into one cache directory of the shared depot, where Julia keeps
  10 files per package and evicts the oldest at each compile. Julia's search of that directory
  lists the files, then opens each one without the precompile lock, so a file that another run had
  just evicted ended the run in `TestEnv.activate` with a `SystemError`. `run-tests.jl` exited 1,
  and `mutate.jl` called the mutant CAUGHT: the intermittent failure of "the warm mode gives the
  cold verdicts, in one process" in CI, where a survivor read as CAUGHT with two workers. Each
  process that loads a copy now has the copy's own depot first in `JULIA_DEPOT_PATH`, removed with
  the copy; the dependencies still load from the shared depot, and a sweep no longer evicts the
  user's own cache files of the package.
- **The Claude Code instructions say to end both strings of an `Edit` on a character that is not
  a space.** An edit whose strings end in a space can write the text without that space.
- **`changelog.d/README.md` says a fragment holds one bullet or more**, as `harness changelog
  --check` accepts.
