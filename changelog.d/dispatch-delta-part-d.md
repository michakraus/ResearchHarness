- **`dispatch-delta.jl` fails on public names that a branch leaves without a docstring.** Each side
  records whether each public name of the package's module tree is undocumented by
  `Docs.undocumented_names` and its defining module by `Base.binding_module`, so new undocumented
  public names, new undocumented public submodules and public names that lose their docstring fail
  as `FAIL: new undocumented public name: <module.>name`. Old undocumented names at the same public
  path and re-exported names of other packages pass, and a binding public at two paths reports once
  under its shorter path.
- **`dispatch-delta.jl` reports uses of removed names in tests, docs, scripts, examples, benchmarks,
  extensions and `README.md`.** Names defined by the package or its loaded extensions on the base
  that no module of the package defines on the head (at least four characters by `length` and not
  operators) are searched as whole words in `.jl` files and in Markdown code spans and fenced code
  blocks, skipping `docs/build/`, `CHANGELOG.md`, `changelog.d/` and `KNOWN_ISSUES.md`, and
  reported as `INFO: gone name still used: <name> at <file>:<line>`. `--api` prints neither new
  line.
