# Scripts

The scripts are command-line tools in `scripts/` of this repository. Agents, skills, git hooks
and people run them from the checkout, for example as
`julia --startup-file=no ~/Research/Harness/scripts/run-tests.jl`. `harness install` copies two
of them into `~/.local/bin`: `gh-token.py` as `gh`, and on macOS `sealed.py` as `ghx`, `glabx` and
`git-credential-sealed` ([The install](sandbox.md#the-install)); the other scripts run from the
checkout. `harness githooks --apply` copies one, `test-layout.jl`, into each repository. A file
that ends in `-test.jl` holds the tests of the script beside it. `.githooks/pre-push` of this
repository runs these test files, as [Development](../development.md) describes.

The Julia scripts load their packages from the environment that `harness install --apply` creates
in `~/.local/share/research-harness/julia/` (see
[The Julia environment](../harness-command.md#the-julia-environment)). The variable
`RESEARCH_HARNESS_JULIA` names another location. So no caller gives `--project`. Always give
`--startup-file=no`: the startup file can load Revise, and its errors then fill the output.

The sections come in groups: the test layout and the test runs, the mutation tests and the
gate, the structure of Julia code, the task files, the token use of sessions, the sandbox of the
CLI frontends, and the update job.

## `test-layout.jl` and `test-layout-test.jl`

`test-layout.jl` parses the test layout of a Julia repository and checks it against the test
convention. The rule `julia-tests` (`rules/julia-tests.md`) describes the convention. The rules
have the tags D1 to D10, and `using`, `seed`, `label`, `compat` and `ci-groups`.

```bash
julia --startup-file=no test-layout.jl --check <repository> ...
julia --startup-file=no test-layout.jl --check-order <repository> ...
```

It prints one line per violation, `<repository>: [<rule>] <what>`, and exits 1 when it finds
one. A repository in the convention gives no output and exit status 0. It does not check rule D6,
the 60 s limit of a `core` file; `run-tests.jl <repository> core` reports that. Nor does it check
the JET part of rule D4, `test/quality/jet.jl` where the package has a hot or kernel path. For
ExplicitImports, rule D4 requires `test/quality/explicit_imports.jl` in every package, rejects
ExplicitImports in `test/quality/aqua.jl`, and checks the group, `test/Project.toml` dependency,
`test_explicit_imports` call, standalone `check_*` calls and public-check flags.

`--check-order` is an opt-in advisory check that `--check` does not run. It verifies that
entries within each group follow UTF-8 code point order (`<=`) by normalised forward-slash
relative path. It prints `<repository>: [order] ...` lines and exits 1 when any group is
unsorted. `--check` and `--check-order` can be combined.

`harness githooks --apply` copies the script into `.githooks/` of each repository. The
`pre-commit` hook (see [Git hooks and workflows](githooks.md)) runs that copy on a commit that
touches `test/`.
`run-tests.jl` and `test-census.jl` read its parser, `layout`.

`test-layout-test.jl` checks the script on a fixture repository in the convention. Each change
of the fixture breaks one rule, and the script must name exactly that rule.

```bash
julia --startup-file=no test-layout-test.jl
```

## `run-tests.jl` and `run-tests-test.jl`

`run-tests.jl` runs the tests of a Julia package and prints a short verdict. The exit status is
the status of the tests: 0 pass, 1 fail, 2 bad arguments or a layout outside the convention, 3 a
failure of the script.

```bash
julia --startup-file=no run-tests.jl <package> [--jobs <n>] [affected [<base>] | select [<base>] | full | list | <unit> ...]
```

- `affected`, the default, runs the `core` test files that the diff against `<base>` (default
  `origin/main`) can reach, and the quality files. With a `test/ci-groups.toml`, it selects from
  every group of that file but `slow`. A changed `Project.toml` runs `full`.
- `select` prints what `affected` runs, and runs nothing. Where that is `full`, it also lists the
  test files that the rest of the diff reaches, which `mutate.jl` and `pins.jl` take as their
  default units. `list` prints the test files, their groups and their labels. `full` runs
  `Pkg.test()`.
- A `<unit>` is a group, a path relative to `test/`, or a part of a testset label.
- `--jobs <n>` runs the selection in n worker processes.

A selection runs in one fresh process through `TestEnv`. The log goes to
`~/Research/.scratch/tests/`. A manifest that another minor version of Julia resolved stays out
of the run: the run then uses a copy of the package, made by `copy-tree.jl`. Outside the
convention's layout, only `full` runs. With `RUN_TESTS_STATE=<file>`, the test process
records in that file whether the tests began and whether the package loads, which exit 1 does not
tell; `mutate.jl` and `pins.jl` read it.

The agents `julia-test-runner`, `julia-builder` and `julia-critic`, the skill `build-part` and the
rules `julia-code` and `julia-tests` use it. `mutate.jl`, `pins.jl`, `gate.jl` and
`dispatch-delta.jl` call it.

`run-tests-test.jl` checks `run-tests.jl`, `mutate.jl` and `test-census.jl` on fixtures. It runs
for about 11 minutes with no output.

```bash
julia --startup-file=no run-tests-test.jl
```

## `test-census.jl`

`test-census.jl` writes a Markdown table of the test layout of each package and experiment
repository. It reads the layout with the parser of `test-layout.jl`.

```bash
julia --startup-file=no test-census.jl [<root> ...]
```

The default roots are `~/Research/Packages` and `~/Research/Experiments`. For each repository
with a `Project.toml` and a `.git`, a row gives these values:

- how `runtests.jl` reaches its files: through `@safetestset`, `@testset`, a bare `include`, the
  table `TESTS` of the parallel form, or a nested `runtests.jl`, with the count of each;
- the gates on `ARGS` or `ENV`;
- where the test dependencies are;
- whether Aqua and JET run;
- the test files that `runtests.jl` does not reach;
- the number of test files whose path mirrors a file of `src/`.

It only reports. No skill or agent calls it. `run-tests-test.jl` holds its tests. Use
`test-layout.jl --check` for a verdict on one repository.

## `mutate.jl`, `mutate-worker.jl`, `mutants.jl` and `mutants-test.jl`

A mutation test changes the source code on purpose, then runs the tests. A test that still
passes does not see the change. These scripts work on a copy of the package under
`~/Research/.scratch/mutants/` and never change the package.

`mutants.jl` writes a mutant list from the lines of `src/` that the diff against `<base>`
(default `origin/main`) adds. It writes one mutant per operator node, for example `<` to `<=`,
`min` to `max`, or a deleted statement. It needs Julia 1.12 or later.

```bash
julia --startup-file=no mutants.jl <package> <out.toml> [<base>]
```

`mutate.jl` runs the mutants. It gives each mutant a verdict: CAUGHT when a unit fails, SURVIVED
when every unit passes, and also NO-COVERAGE, UNKNOWN and INVALID. A run in which no test saw the
code, because the test environment or the mutated package does not load, is UNKNOWN. The copy
leaves out a manifest in `test/` that git does not track, because `TestEnv` can fail on it.

```bash
julia --startup-file=no mutate.jl <package> <file> <from> <to> [<unit> ...]
julia --startup-file=no mutate.jl <package> --list <mutants.toml> [--only <verdict>] [<unit> ...]
julia --startup-file=no mutate.jl <package> --warm <mutants.toml> [--jobs <n>] [--only <verdict>] [<unit> ...]
julia --startup-file=no mutate.jl <package> --check <mutants.toml>
```

The list modes write a result file under `~/Research/.scratch/mutants/`, named for the package
directory and the list, and print its path on the `result:` line. A run prints a `start:` line
first, and the list modes print a `progress:` line when the run of a mutant ends. Each line is
flushed, so a log that the output is redirected to shows the run while it goes on. `--check`
runs nothing and says VALID or INVALID for each mutant. The checks need `fatou` on the `PATH` and
Julia 1.12 or later. Without units, the script runs the units that the diff against `origin/main`
reaches. A cold run of a mutant stops at its first failing test (`JULIA_TEST_FAILFAST`), because
one failure catches the mutant; `pins.jl` runs every unit.

`mutate-worker.jl` is the warm worker of `mutate.jl --warm`. `mutate.jl` starts it. Do not run
it by hand.

The skills `build-part` and `plan-parts` and the agents `julia-builder` and `julia-critic` use
`mutate.jl`. The skill `build-part` uses `mutants.jl`. `mutants-test.jl` checks `mutants.jl`
(`julia --startup-file=no mutants-test.jl`). The tests of `mutate.jl` are in
`run-tests-test.jl`.

## `pins.jl`

`pins.jl` runs the tests of a branch on the code of its base. A test that passes there pins
behaviour. A test that fails there reproduces the defect that it names.

```bash
julia --startup-file=no pins.jl <package> <base> [<unit> ...]
```

`<base>` is a git ref, such as `origin/main`, or a directory that holds the `src/` and `ext/` of
the base. The run uses a copy under `~/Research/.scratch/mutants/`: the tree of the branch with
`src/` and `ext/` of the base. A `<unit>` is as for `run-tests.jl`. Without units, the script
runs the units that the diff against `origin/main` reaches.

The script gives one verdict for all units: PINS when every unit passes, FAILS when one fails. For a
verdict per test file, give one unit per call. An exit of `run-tests.jl` other than 0 or 1 gives
UNKNOWN, and so does a run whose test environment or package does not load.

The skill `build-part` and the agents `julia-builder` and `julia-critic` use it.
`run-tests-test.jl` holds its tests.

## `copy-tree.jl`

`copy-tree.jl` copies the directory of a package into a new or empty directory, for a run or a
probe on a copy.

```bash
julia --startup-file=no copy-tree.jl <package> <dir>
```

The copy is Julia's own `readdir` and `cp`, with no external program: in some sandboxes, rsync
cannot enter a new directory under `~/Research/.scratch`, while `cp` writes there. It leaves out
each entry whose name matches a pattern of `LEFT_OUT`, at any depth and in any case of its
letters: `.git`; `.claude`, whose `.cc-writes` the sandbox refuses to create in a copy;
`.githooks`, whose write the sandbox denies under `~/Research`; and each name whose read the
sandbox denies, `.env`, `.env.*`, `secrets`, `*.pem`, `*.key`, `id_rsa*` and `id_ed25519*`. It
matches a name before any `stat`, so it never reads such a file. It copies a symbolic link as a
link and keeps the mode of each file. It refuses a directory that is not empty.

`run-tests.jl`, `mutate.jl`, `pins.jl` and `dispatch-delta.jl` call its `copy_tree`, which also
takes paths to leave out, relative to the package, such as a manifest of another Julia. The
critic of the skill `build-part` makes its copy with the command above. `run-tests-test.jl` checks
it on fixture trees, and the script cases of `harness test` check its patterns against the
settings.

## `base-tree.jl` and `base-tree-test.jl`

`base-tree.jl` puts the tree of one commit of a package into a new or empty directory, for a probe
on the unmodified tree.

```bash
julia --startup-file=no base-tree.jl <package> <ref> <dir> [<path> ...]
```

With paths, it writes only those paths of the tree. It prints the directory, the number of files
and the commit. It refuses a directory that is not empty, so that no old file stays in the tree.
It does in one call what `git archive <ref> | tar -x` does, but with no permission prompt: a
worktree-isolated agent cannot run a pipeline that holds `git`, and `git archive -o` asks.

The tree leaves out every directory and file named `.githooks`, at any depth below the package.
The sandbox denies the write of a `.githooks` under `~/Research`, and every package tracks one, so
the whole tree cannot be written there; no probe runs a hook. A named path inside a `.githooks` is
refused before anything is written. `git show <ref>:<path>` prints such a file without writing it.

The skill `build-part` names it for the agents `julia-builder` and `julia-critic`, and the agent
`julia-pr-reviewer` names it for its probes. `dispatch-delta.jl` calls it for the base of a
run. `base-tree-test.jl` checks it on the commits of this repository and on fixture repositories,
in about 3 s.

## `gate.jl` and `gate-test.jl`

`gate.jl` runs the checks that a script can run before a critic reviews the head of the branch,
and writes one short report, `<out-dir>/gate.md`.

```bash
julia --startup-file=no gate.jl <package> <out-dir> [--base <ref>] [--quick] [--named <list>]... [--units <unit>]... [--jobs <n>] [--no-sweep]
```

The steps run in this order, the cheap ones first, and each step that runs a program writes its log
under `<out-dir>`. `--quick` runs the first four only, the title of the report says so, and
`--quick` with `--named` is a wrong command, because a quick run gives no verdict on a mutant.

1. `static`: the stages `changelog` and `tense` of
   [`check.jl`](githooks.md#check-jl-and-check-test-jl) on `<base>...HEAD`, and `ast-grep scan`, with
   a limit of 60 s, on the `.jl` files that this range adds or changes. The step fails when a stage
   fails or a hit of severity `error` holds a line that the range adds. A hit of severity `error`
   on other lines, and one of severity `warning` or `hint`, is information in the detail. The step
   gives no verdict, unless a stage fails, where `ast-grep` has no
   [trusted configuration](githooks.md#pre-commit-pre-commit-jl-and-pre-commit-test-jl), is not on
   the `PATH`, cannot start, applies no rule, fails, runs out of time, or gives output that is not
   one JSON object per line. It also gives no verdict if a `.jl` file of the range has an uncommitted change, because
   ast-grep reads the file on disk and the verdict is on `HEAD`. A range with no `.jl` file runs no
   ast-grep, and the two stages decide.

2. `format`: JuliaFormatter on the same `.jl` files. A renamed file is in the list under its new
   path, as in the `static` job of CI. A file that JuliaFormatter would change, that it cannot
   parse, or that is not on disk fails the step, and the detail names it.
3. `dispatch`: `dispatch-delta.jl <package> <base>`, with its output in `dispatch.log`. Exit 1
   with `Verdict: FAIL` fails the step, exit 0 with `Verdict: PASS` passes it, and every other
   run gives no verdict: exit 2 or 3, no `Verdict:` line, or a word that does not match the exit
   code, as after a signal. The script's `FAIL:`, `UNKNOWN:` and `INFO:` lines are the step's
   detail. The step runs JET. Three packages were measured, each against a base ten commits
   back, on Julia 1.13.3. On a small package, about 1 200 lines of `src/` with one direct
   dependency, the whole run took 17 s, with JET steps of 1–2 s, at a load average of 5. On a
   large package, about 18 000 lines of `src/` with 14 direct dependencies, the whole run took
   170 s, with JET steps of 42–43 s, at a load average of 8. On a medium package, about 9 000
   lines of `src/` with 15 direct dependencies, the whole run took 76 s, with JET steps of 7 s,
   at a load average of 13. Each run had a warm depot. No JET step comes near 300 s, so
   the step does not pass `--no-jet`.
4. `doctests`: `run-tests.jl <package> doctests`, where the range changes a file under `src/`,
   `ext/` or `docs/`, or `README.md`. For any other range, and for a package with no
   `test/quality/doctests.jl`, nothing runs, and the step is information that says why.
5. `tests`: `run-tests.jl <package> affected`, which runs no doctest.
6. `named`: `mutate.jl --warm` on a copy of each `--named` list. A mutant that is not CAUGHT
   fails the step. The units of a list are the mirrors of the files that its mutants edit:
   `<path>.jl` for `src/<path>.jl` where `test/<path>.jl` exists. A file with no mirror, such as
   a file under `ext/`, gets the test files, of any group, that name a function whose method a
   mutant of the list changes in that file, in the test file itself or in a file that it
   includes. Where no test file names one, it gets those, of any group, that name a function of
   `src/` or `ext/` that calls one; where none does, the test files of the groups of `affected`
   that name a name that the file alone of `src/` and `ext/` defines; and where none does, the
   test files that `affected` selects for a change of that file alone. A detail line names the
   file and the rule, and for the first two rules the functions. Where no rule gives a test
   file, the list runs with the default units of `mutate.jl`, the test files that the diff against
   `origin/main` reaches, and the detail line says so. In a large package so many units can take
   more than the cold time limit of the smoke mutant, which then gives no verdict. `--units`
   (repeatable) gives the units of every list instead. The step's numbers name its units.
7. `generated`: `mutants.jl` against `<base>`, then `mutate.jl --warm --jobs <n>` (4 by
   default). The survivors are information for the critic, not a failure. `--no-sweep` omits
   this step.

The exit status is 0 when each step that can fail passes, 1 when a step fails, 2 on bad
arguments, as a `<base>` that git cannot compare with `HEAD`, and 3 when a step gave no verdict and
no other step failed. The dispatcher of the skill `build-part` runs it with `--quick` before the
critics of each round of a Julia part, and starts no critic until it exits 0. It runs it with
`--no-sweep` beside each critic round, with the builder's list of named mutants and, in a verify
round, the fix round's list; its exit status is the round's verdict on the named mutants.

`gate-test.jl` checks each step on given outputs, the static step also with a stand-in for
`ast-grep`, the order of the steps, the units of a named list on a fixture package, and the refusal
of bad arguments (`julia --startup-file=no gate-test.jl`). It does not run the whole gate.

## `dispatch-delta.jl` and `dispatch-delta-test.jl`

`dispatch-delta.jl` loads the base and the head of a package side by side and compares their
method tables, ambiguities, piracies, abstract fields, stale explicit imports, undocumented public
names, uses of removed names and JET reports.

```bash
julia --startup-file=no dispatch-delta.jl <package> <base> [--timeout <s>] [--no-jet] [--api]
```

The head is the working tree of `<package>` as it is; `<base>` is a git ref of it. The script
writes the base with `base-tree.jl` into its run directory,
`~/Research/.scratch/dispatch-delta/<Pkg>-<stamp>-<pid>/`, and copies the head's `Manifest.toml`
into it, so that both sides load the same versions, where that manifest holds every package under
`[deps]` of the base; else the base resolves its own, and the `manifest:` line names the packages
that the head's manifest lacks. Where another minor version of Julia resolved the head's
`Manifest.toml` or `test/Manifest.toml`, neither side gets one, and the head runs from a copy
without it, as in `run-tests.jl`. Each side loads in a fresh process group of its own, both at
once (with `--api`, one after the other), as `run-tests.jl` loads a driver: `--project=<tree>`,
the harness environment last in `LOAD_PATH`, then `TestEnv.activate()`. Each side writes
`<side>.json`: the package, the side, the Julia version, whether its tree held a `Manifest.toml`,
the versions of Aqua and the dependencies, the packages that the side has loaded, its public
names (with whether each docstring is missing and its defining module), the names defined and
bound by its own modules, one record per own method, the ambiguities and piracies, the abstract
fields, and, without `--api`, the stale explicit imports. Then it runs JET into `<side>-jet.json`.
Its output goes to `<side>.log`.
The script removes the base tree at its end and keeps the JSON files and the logs.

The own methods of a side are the methods of the package's module tree and of each extension that
loads once the side loads the weak dependencies that its test environment provides. The key of a
method is its signature with the full path of each name that Base and Core do not export, less
the path of the package's root module, with its type variables renamed `_1`, `_2`, … by position
and the digits of gensym names stripped; its file and line print beside it. So a method that moves
to another line or file is the same method, and a `using` in the root module changes no key. A
head that only reorders the `where` list of a method changes its key: a finding of that method
reads as new, and its old key as gone.

The generic of a `Core.kwcall` method is its keyword function, and its other methods are that
function's `Core.kwcall` methods. A method record names the package of its generic in
`generic_package`; a method on an external generic prints as an added method only where the base
loaded that package.

The abstract fields of a side are the fields of the struct types of the package's module tree whose
types are not concrete up to type variables, the rule of `concrete-fields.jl`, whose
`concrete_field_violations` the script calls on the root module. The extension modules are not
read. The record `fields` holds one entry per field: `type`, the path of the struct from the root
module, such as `<Pkg>.Sub.S`; `field`, its name; and `fieldtype`, its type as `show` prints it,
so `v::AbstractVector{T}` prints as `AbstractArray{T, 1}`. All three are the key, so a branch fails
only on a field that the base lacks; an old violation does not fail it. A field whose abstract type
changes reads as new, as does a field whose struct moves to another module or renames a type
variable, and its old record reads as gone. No argument exempts a field, and a line names no file,
because Julia records no location for a type.

The stale explicit imports of a side are the rows with `stale` of ExplicitImports'
`improper_explicit_imports(<root>; strict = false)`, whose result for the root module holds the
modules below it and below each loaded extension. The record `stale` holds `imports`, one entry per
stale import with its `module`, `name`, `file`, `line` and `used`, and `unknown`, one entry per
module that has no records, with its `module` and `reason`. A module for which `strict = true`
returns `nothing` is unknown, because ExplicitImports cannot read part of it and a used name may
read as stale; so is each root module where the call raises, and every module, as the empty
module, where ExplicitImports does not load. The key of an import is its module and its name, so an
import that moves to another line is not new. `used` names each of `test/`, `docs/`, `scripts/` and
`ext/` of the side's tree where a `.jl` or `.md` file holds `<module>.<name>`, word bounded: such a
caller reaches the name through the import. The comparison leaves out each module that either side
has as unknown, and each module below it.

Each public name of `public_bindings` also records whether its docstring is missing, by
`Docs.undocumented_names` called on each module, and which module defines the binding, by
`Base.binding_module`. Without `--api`, a public name defined by a module of the root module's
tree that has no docstring on the head and is no undocumented public name of the base at the same
public path fails. One binding that is public at two paths gives one line, with the shorter path.
Re-exported names of other packages or `Base` do not fail, aliases of documented bindings count as
documented, and a new public submodule without a module docstring fails.

Each side also records `defined`, every name without a leading `#` that an own module (the root
module's tree and the loaded extensions) defines by `Base.binding_module`, and `bound`, every name
without a leading `#` that is `isdefined` in any own module (`import` and `using` included). Without
`--api`, each name in the base's `defined` and not in the head's `bound` that has at least four
characters by `length` and is no operator is searched as a whole word in the `.jl` files and the
backtick spans and fenced code blocks of the `.md` files under `test/`, `docs/` (without
`docs/build/`), `scripts/`, `examples/`, `benchmark/`, `benchmarks/`, `ext/` and `README.md` of the
head. Each hit is information and does not change the verdict.

| line | means | exit |
|:--|:--|:--|
| `FAIL: new own-own ambiguity: <key> \| <key>` | `Test.detect_ambiguities` finds a new pair of own methods | 1 |
| `FAIL: new own-external ambiguity: <own key> \| <key>` | a new pair of an own and another method | 1 |
| `FAIL: new piracy: <key> at <file>:<line>` | Aqua's piracy hunt on the package's module tree, not on `ext/`; no argument exempts a piracy | 1 |
| `FAIL: new abstract field: <type>.<field>::<field type>` | a field of the package's module tree, not of `ext/`, whose type is not concrete up to type variables and that the base lacks | 1 |
| `FAIL: new stale import: <module>: <name> at <file>:<line>` | a stale import that the base lacks, and that no file of `test/`, `docs/`, `scripts/` or `ext/` names as `<module>.<name>` | 1 |
| `FAIL: new undocumented public name: <module.>name` | a public name defined by the root module's tree that has no docstring on the head and is no undocumented public name of the base at the same public path | 1 |
| `FAIL: the head does not load: <error>` | with a `log:` line; also where an extension whose triggers the test environment provides does not load | 1 |
| `UNKNOWN: the base does not load: <error>` | with a `log:` line | 3 |
| `UNKNOWN: <side> does not resolve: <error>` | `TestEnv.activate()` failed | 3 |
| `UNKNOWN: <side> timed out after <n> s` | the side's process group was killed at its limit | 3 |
| `UNKNOWN: <side> ended by signal <n>` | a signal that the script did not send ended the side | 3 |
| `UNKNOWN: <side> gave no result, exit code <n>` | the side wrote no JSON and no error | 3 |
| `UNKNOWN: jet: <side> timed out after <n> s` | the JET step was killed at its own limit | — |
| `UNKNOWN: jet: <side> ended with <signal or exit code>` | the side ended in its JET step | — |
| `UNKNOWN: stale imports: <module>: <reason>` | ExplicitImports cannot analyse the module, or raised on it, on either side | — |
| `UNKNOWN: stale imports: ExplicitImports does not load: <error>` | no side records a stale import | 3 |
| `INFO: added method: <key> at <file>:<line>` | a new method of a generic that has a method on the base, with one `  other:` line per other method: all of an own generic, the intersecting ones of an external generic | — |
| `INFO: new JET report: <type>: <message> in <key>` | a JET report that the base lacks | — |
| `INFO: gone …` | a piracy, an ambiguity or a JET report that the head removes | — |
| `INFO: gone abstract field: <type>.<field>::<field type>` | an abstract field of the base that the head lacks | — |
| `INFO: new stale import, used in <dirs>: <module>: <name>` | a new stale import that a file of those directories names as `<module>.<name>`; the caller changes, the import goes | — |
| `INFO: gone stale import: <module>: <name>` | a stale import of the base that the head lacks | — |
| `INFO: gone name still used: <name> at <file>:<line>` | a name defined by an own module on the base and bound in no own module on the head, still used in code under `test/`, `docs/` (without `docs/build/`), `scripts/`, `examples/`, `benchmark/`, `benchmarks/`, `ext/` or `README.md` | — |
| `INFO: dependency drift: <name> <base> -> <head>` | a dependency or a tool of another version on each side | — |

The last line is `Verdict: <PASS|FAIL|UNKNOWN> — <f> FAIL, <u> UNKNOWN, <i> INFO`. The exit status
is 0 on PASS, 1 on a `FAIL:` line, 2 on bad arguments, and 3 when a side, or with `--api` a key,
gave no verdict, or ExplicitImports does not load, and no line failed. `--timeout` gives each side
that many seconds to write its JSON, 600 by default, and the JET step as many again from that
moment. `--no-jet` leaves out the JET step.

Each side also records the public API of its package. `public` holds one record per public name,
with its `module` (the path below the root module, `""` for the root), its `name`, its `kind`
(`function`, `type`, `module` or `other`), whether its docstring is missing (`undocumented`),
whether the root module's tree defines it (`own`), and its defining module (`owner`): the names
with `Base.ispublic` that are defined in the root module and in each submodule that is itself a
public name of its parent, recursively. Each method record gets `api`, which is true where its
generic is the value of a public name (a function, a callable object, or a type's constructor) or
an external generic, and `kwargs`, its keyword names, with a keyword slurp as `name...`.

`--api` compares the API of the head with that of the base; the release skill `julia-release`
runs it with the last release tag as the base. The base side runs first. The head side starts once
the base side has ended, reads `base.json`, and writes its `cover` of it into `head.json`; where
the base wrote no `base.json`, the head does not start. `cover` gives each base public name as
`public`, `demoted` (the head defines it in that module, not public) or `gone`, and each base
method with `api` whose key the head lacks as `covered`, `removed` or `unknown`. The head
evaluates such a key in its root module, after it replaces each leading qualifier `X` of `X.T`
that the root module does not bind and that names a loaded package by that package. An own method
`m` of the head covers the key where the signature is a subtype of `m.sig`; a method of another
package, such as a fallback of Base, is no cover. An `UndefVarError` of an own name that is no
leading qualifier of the key marks the key `removed`; any other error marks it `unknown`, as does
an `UndefVarError` of a gensym name, which holds `#`. A key that is not a printed type is not
evaluated, and is `unknown` too.
`--api` runs no JET, records no stale import, and prints no line of the default comparison:

| line | means | exit |
|:--|:--|:--|
| `FAIL: gone public name: <module.>name` | the head does not define a base public name in its module | 1 |
| `FAIL: no longer public: <module.>name` | the head defines it there, and it is not public | 1 |
| `FAIL: removed method: <key> at <file>:<line>` | no own method of the head covers a base API method; the location is the base's | 1 |
| `FAIL: removed keyword: <function> <name>` | no head method of the function takes a keyword name that a base API method takes; a slurp takes every name | 1 |
| `UNKNOWN: key: <key>: <error>` | the key does not evaluate in the head | 3 |
| `INFO: covered: <base key> by <head key>` | an own head method with another key covers the base method | — |
| `INFO: new public name: <module.>name` | a public name that the base lacks | — |

The lines of a side that gives no records, such as `UNKNOWN: the base does not load:`, stay as in
the default mode. `--api` does not compare the structure of a public type: its fields, its type
parameters and its supertype. A name that the base exports and the head declares only `public`
stays public, because `Base.ispublic` is true for both, although a caller that relies on `using`
for that name breaks.

The step `dispatch` of `gate.jl` runs it, and the agent `julia-branch-verifier` runs it for its
point 3 on every branch.

`dispatch-delta-test.jl` checks it on small packages that use the standard library only, which it
builds with git under `tempdir()` (`julia --startup-file=no dispatch-delta-test.jl`, about
6 minutes at a load average of 10).

## `hostile.jl` and `hostile-test.jl`

`hostile.jl` runs the base and the head of a package side by side on a structured table of
hostile numeric inputs — extreme scales within each case's stated range, multiple numeric element
types, and dual numbers — and compares their results. It is ready for the adoption trial and is
not wired into `gate.jl`.

```bash
julia --startup-file=no hostile.jl <package> <base> <cases.jl> [--timeout <s>]
```

The head is the working tree of `<package>` as it is; `<base>` is a git ref of it that does not
start with `-`. The script exports the base with `base-tree.jl` into a unique run directory under
`~/Research/.scratch/hostile/`, copies a compatible head `Manifest.toml` into the base tree,
relocates external or missing relative dependency paths in copied project `[sources]` and
manifests against `<package>`, and runs the head from a copy through `copy-tree.jl` when it has
foreign manifests or no `Manifest.toml` (leaving `<package>` unchanged). Both sides run in
separate process groups with `--project=<tree>`, the harness Julia environment appended to
`LOAD_PATH`, and `TestEnv.activate()`. `--timeout` defaults to 600 positive finite seconds per run;
past the limit, the script sends `SIGTERM` and then `SIGKILL` to the side's process group. `SIGINT`,
`SIGTERM`, and `SIGHUP` forward termination to active child process groups and remove scratch
copies; `SIGKILL` cannot be caught and can leave child groups or scratch copies behind.

`<cases.jl>` evaluates in a fresh module with the package loaded (supporting `include` and
`@eval`) to a vector of `NamedTuple`s. Each entry defines:

- `name::AbstractString`: a unique, non-empty, single-line case name;
- `args::Function`: `(T, s) -> Tuple`, returning positional arguments for element type `T` and
  scale `s::Float64`;
- `call::Function`: `(args...) -> result`;
- `range::Tuple{Real, Real}`: `(lo, hi)` with finite `0 < lo <= hi`;
- `omit` (optional): a mapping from omitted type tags (`:Float32`, `:Float64`, `:BigFloat`,
  `:Int`, `:Dual`) to non-empty, single-line reason strings.

For each case, the script supplies `Float32`, `Float64`, `BigFloat`, `Int`, and
`ForwardDiff.Dual{Nothing, Float64, 1}` whenever `ForwardDiff` is loadable in the side's test
environment. When `ForwardDiff` is absent from the test environment, `:Dual` is skipped with an
`INFO:` note; when `ForwardDiff` is declared in the test environment and fails to load, the load
error is recorded in `INFO:` rather than claiming absence. For `range = (lo, hi)`, it runs `lo`,
`1.0` only when `lo <= 1 <= hi`, and `hi`, deduplicated and sorted; no scale outside `[lo, hi]`
runs.

| line | means | exit |
|:--|:--|:--|
| `FAIL: non-finite result: <case> [T=<tag>, scale=<s>]` | all numeric inputs from `args(T, s)` are finite and head returns a non-finite numeric scalar, array, tuple or named tuple | 1 |
| `FAIL: wrong element type: <case> [T=<tag>, scale=<s>]: got <E>, expected <expected>` | head returns a numeric value (excluding `Bool` and `AbstractArray{Bool}`) whose element type violates the contract for `T` (`Float32`, `Float64`, `BigFloat` keep `real(E) === T`; `Dual` keeps `real(E) <: ForwardDiff.Dual`; `Int` keeps a concrete `Number`) | 1 |
| `FAIL: head threw where base returned: <case> [T=<tag>, scale=<s>]: <error>` | base returned a value and head threw an error | 1 |
| `FAIL: the head does not load: <error>` | with a `log:` line | 1 |
| `UNKNOWN: the base does not load: <error>` | with a `log:` line | 3 |
| `UNKNOWN: base could not load cases file: <error>` | head loaded `<cases.jl>` and base failed to evaluate it | 3 |
| `UNKNOWN: <side> does not resolve: <error>` | `TestEnv.activate()` failed | 3 |
| `UNKNOWN: <side> timed out after <n> s` | the side's process group was stopped at its limit | 3 |
| `UNKNOWN: <side> ended by signal <n>` | a signal that the script did not send ended the side | 3 |
| `UNKNOWN: <side> gave no result, exit code <n>` | the side wrote no JSON and no error file | 3 |
| `INFO: ...` | any other base-head difference (values differing beyond `8 * eps(real(T)) * max(one(real(T)), abs(b), abs(h))`, differing concrete types, base threw while head returned, both threw, omitted types with reasons, absent or unloadable `ForwardDiff`, or `args` errors on both sides) | — |

The last line is `Verdict: <PASS|FAIL|UNKNOWN> — <f> FAIL, <u> UNKNOWN, <i> INFO`. The exit
status is 0 on `PASS`, 1 on `FAIL`, 2 on bad CLI arguments (before running git or the package) or
invalid case definitions (after loading the package in the side subprocesses, with a diagnostic on
`stderr`), and 3 on `UNKNOWN` with no `FAIL`.

`hostile-test.jl` checks `hostile.jl` on small git fixture packages under `tempdir()`, including
an offline stub `ForwardDiff` package for the `:Dual` cases
(`julia --startup-file=no hostile-test.jl`).

## `julia-methods.jl` and `julia-methods-test.jl`

`julia-methods.jl` lists every method of a Julia name, with its signature and location. It does
not load the package, so it works on a package that does not load. It finds a module-qualified
definition such as `Base.length(x::Problem) = …` too.

```bash
julia --startup-file=no julia-methods.jl <package-dir> <name> [<name> …]
julia --startup-file=no julia-methods.jl <package-dir> --all
```

The first argument is a path. Keep `--startup-file=no`: a startup file that loads Revise starts
its file watcher, whose EMFILE errors on stdout can bury the report. The script asks the language
server of `fatou` for the symbols of each file, through `fatou-lsp.jl`. It reports definitions
only. It does not say which method a call dispatches to, and it does not find callers. On an empty
result, the script exits with status 1; an empty result is not a negative result.

A name on the command line can have definitions with more than one qualified spelling, such as
`f` and `M.f`, or `A.f` and `B.f`. The definitions do not tell whether such methods extend one
function or several. So the script prints the full listing, then one line per such name that
names its spellings and points to `search_methods` and `julia-callers.jl`, and exits with
status 3. With `--all`, the heading of such a name carries the mark
`more than one qualified spelling`, and the status stays 0 or 1. Status 0 does not prove one
function: `f` defined in two submodules has one spelling and names two functions.

The rule `julia-code` and the agents `exhaustive-auditor`, `julia-branch-verifier`,
`julia-critic` and `julia-load-doctor` use it. For dispatch, use Kaimon's `search_methods` on a
warm session. For callers, use `julia-callers.jl`.
[Structural questions about Julia code](#structural-questions-about-julia-code) compares the tools.

`julia-methods-test.jl` runs the script against the real `fatou` on small fixture packages that
it writes under `tempdir()`, or prints a skip line where no `fatou` is on the `PATH`
(`julia --startup-file=no julia-methods-test.jl`, about 75 s). It also checks that CI runs it,
that `development.md` gives the number of test files in the CI matrix, and that this section and
the script's header state status 3. CI runs it on Linux.

## `concrete-fields.jl` and `concrete-fields-test.jl`

`concrete-fields.jl` lists the fields of a package's structs whose types are not concrete up to
type variables. Code that reads a field whose type is not concrete cannot infer a concrete type
for the value it reads.

```bash
julia --startup-file=no concrete-fields.jl <package>
```

The rule is *concrete up to type variables*. A field type passes when it is a type variable, with
any bound; a DataType that is not abstract and whose type parameters all pass; or exactly
`Union{Nothing, X}` or `Union{Missing, X}`, where `X` is not a `Union` and passes, so
`Union{Nothing, Missing}` passes too. A type parameter that is not a type, such as the `2` of
`Array{T, 2}` or the `3` of `Val{3}`, passes. A `Vararg` passes when its count is a value or a
type variable and its element type passes. Every other field type is flagged: `Function`, `Any`,
an abstract type such as `AbstractVector{T}`, a bare or partly applied `UnionAll` such as `Matrix`
or `Array{T}`, every other `Union`, a `Vararg` with no count such as that of `Tuple{Vararg{Int}}`,
and a type with a parameter that fails, such as `Vector{Real}` or `Dict{Symbol, Any}`.

The script reads each struct type, mutable or not, whose `parentmodule` is the package's root
module or one of its submodules, recursively, and each type once, however many names bind it. It
does not read a type that another module defines and the package only binds; a type whose name
starts with `#`, such as the type of a closure; an abstract type; or a struct without fields.

The script loads the package, by the `name` of its `Project.toml`, in a fresh process with
`--project=<package>`. It resolves and instantiates nothing, so the package's environment must be
instantiated. It prints one line per violation,
`<Type path>.<field>::<field type>`, such as `Example.Inner.Cache.x::Real`, and then the verdict:

| line | means | exit |
|:--|:--|:--|
| `Verdict: PASS — 0 violations` | every field passes | 0 |
| `Verdict: FAIL — <n> violations` | after the lines of the violations | 1 |
| `UNKNOWN: the package does not load: <error>` | the import fails, and the full error goes to stderr; or the process that loads the package ends without a verdict, such as by an `exit` in the package's code or by a signal | 3 |

The process that loads the package reports its verdict in a file, not in its exit code. The
script passes the path of that file as the last of the process's `ARGS`, in a temporary directory
that it removes after the run. A file that is absent or holds anything but `0`, `1` or `3` gives
the `UNKNOWN` line, with the exit code and the signal of the process. So an `exit` in the
package's own code, such as in its `__init__`, gives `UNKNOWN` whatever its exit code. Package
code that finds the path in `ARGS` and writes `0`, `1` or `3` to that file itself is not guarded.

Bad arguments, such as a directory with no `Project.toml`, print the usage line to stderr and
exit 2. In process, `concrete_field_violations(M::Module)` returns the violations of a loaded root
module as named tuples `(; type, field, fieldtype)`, sorted by the type's path and then by the
field's position.

Three limits. The script does not read the extension modules of `ext/`. It takes no `allow`
argument and no other exception list: a flagged field is fixed in the package. And it reads one
package per call, so a census of the packages runs it once for each package. No skill or agent in
this repository calls it by name.

`concrete-fields-test.jl` checks the rule and the walk on fixture modules in its own process, and
the command line on small fixture packages that it writes under `tempdir()`
(`julia --startup-file=no concrete-fields-test.jl`, about 20 s at a load average of 21). CI runs
it on Linux.

## `fatou-lsp.jl` and `fatou-lsp-test.jl`

`fatou-lsp.jl` is a small client of the language server `fatou lsp`. It is a module that other
scripts include; it has no command line. `julia-methods.jl` uses it.

It gives these functions: `lsp_open`, `lsp_close`, `initialize`, `did_open`, `document_symbol`,
`references` and `flatten`. `document_symbol` returns every symbol of one file. A method is a
symbol of LSP kind 12, and only such a symbol carries a signature. `references` answers only for
an unqualified name; treat an empty result as unknown.

`lsp_close` stops the server with the `shutdown` and `exit` messages of the protocol, and returns
whether the server stopped. Do not ignore a `false`: a server that does not stop stays in memory.
The variable `FATOU_LSP_BIN` names the `fatou` binary, when the script cannot find it.

`fatou-lsp-test.jl` checks that the script finds a native `fatou` on the `PATH`, and the platform
binary below an npm prefix. It also runs the client against the real `fatou`, or prints a skip
line where none is on the `PATH` (`julia --startup-file=no fatou-lsp-test.jl`). CI runs it on
Linux.

## `julia-callers.jl` and `julia-callers-test.jl`

`julia-callers.jl` finds the callers of a function in a running Julia session. It reads the
lowered code of each method that the target modules define. So it also sees a module-qualified
definition, and a call inside a closure, which it reports under the name of the method that
encloses the closure. Include it in a session that has loaded the packages, for example through
Kaimon:

```julia
include(".../julia-callers.jl")
callers(ExampleBase.nsamples, [Example, Other])
dead(Example.compute_difference, [Example])
```

It sees only what the session has loaded, and the copy of each package that the manifest
resolves, not the working tree. Test files and unloaded package extensions are not in the
result. So a `dead` verdict means "nothing loaded calls it", not "nothing calls it".

The rule `julia-code` and the agents `exhaustive-auditor` and `julia-branch-verifier` use it. For
a package that does not load, use `julia-methods.jl` for the definitions, and a text search for
the uses.

## Structural questions about Julia code

Julia dispatches on all arguments, so a method added to an existing function is not a new name. A
text search for the name finds the new call site and says nothing about the methods that exist.
The usual way to implement an interface is a module-qualified definition, such as
`ExampleBase.nsamples(p::Problem) = …`, and no text search recognises it as a definition. An index
keyed by the qualified name and without the signature merges every method of one name in one file
into one entry. Four tools read the code as Julia, or at least keep the enclosing definition:

| the question | the tool |
|:--|:--|
| which methods exist, and where, without loading the package | [`julia-methods.jl`](#julia-methods-jl-and-julia-methods-test-jl) |
| which method runs for given argument types | Kaimon `search_methods` on a session that loads the package |
| which methods take a type as an argument | Kaimon `search_methods` with the type as the query |
| who calls a function, and whether it is dead, where the package loads | [`julia-callers.jl`](#julia-callers-jl-and-julia-callers-test-jl) |
| a pattern across many repositories | Kaimon `grep_code` with an absolute `path` |

`julia-methods.jl` needs no session and no manifest, so it is the only one of these tools that
works on a package that does not load. It reports definitions only.

`search_methods` answers dispatch on real argument types. It sees the methods that a package
generates at load time, such as the methods of a `for … @eval` loop, which no parser sees. It
answers about the copy of each package that the manifest resolves, in the depot, not about the
working tree, and that copy can be a version behind. A question about the code that you are about
to change is a question about the working tree. One session also loads one set of packages and
their dependencies, and packages with conflicting compat bounds cannot share a session.

`julia-callers.jl` reads the code of the loaded packages, so it skips a file that no `include`
reaches, which a text search reports as live.

`grep_code` runs a regular expression over the working tree, needs the Kaimon server and no
session, and gives each hit its enclosing function or struct. It respects `.gitignore` unless
`no_ignore = true`. It caps the hits that it prints and states the true total in its header, so
read the header before you conclude anything about completeness. A hit is text: it does not tell
a definition from a call.

**An empty result is unknown, never a negative.** Each tool is blind in its own way:

| tool | blind to |
|:--|:--|
| `julia-methods.jl` | uses, dispatch, and methods that a macro or `@eval` generates; `references` on a qualified name returns 0 |
| Kaimon `search_methods` | code that the session does not load (a package that does not load, the tests, an unloaded extension) and the working tree |
| `julia-callers.jl` | the same, and calls that `eval` or string interpolation builds |
| `grep_code` and `grep` | a qualified definition as a definition; a local variable with the same name counts as a use |

State which tool gave an answer. When two tools disagree, say which answer you believe and why.
The agent `exhaustive-auditor` makes a claim that nothing uses a name, from a text sweep of the
whole scope.

## `parts-table.awk`

`parts-table.awk` extracts the parts table and the file-collision map from a task file. A task
file is a Markdown plan in `Tasks/`, and a part is one unit of its work. The output is much
shorter than the file.

```bash
awk -f parts-table.awk "Tasks/<file>.md"
```

It writes two record types, separated by tabs, in the order of the file:

```text
PART       part  repository  sections  tier  state
COLLISION  repository  file  parts
```

It reads the columns by name, not by position. A column that the table does not have gives an
empty cell. A file with no `## Parts` section gives no output: the task has no parts. The script
does not change the file.

The skills `build-part` and `build-reviewed` and the agents `advisor`, `arbitrator` and
`part-critic` run it; `part-builder` gets its output from its caller. `spec-gate.py` and
`spec-bundle.py` call it.

## `spec-gate.py`

`spec-gate.py` is the spec gate of the skill `build-part`. It checks that a part of tier `build`
in `Packages/` or `Experiments/` has its edges and its mutants. The sections that the part names
must hold the labels **Decided at the edges** and **Tests catch**.

```bash
python3 spec-gate.py "<task file>" [<part> ...]
```

With no part named, it checks each open `build` part of the file. A part that is merged,
declined, done or in review is not open. A named part is checked in any state. A part outside
`Packages/` and `Experiments/` is exempt.

It also checks that the **Files** of each checked part other than a `direct` one lie in one
repository. An isolated builder cannot write outside its worktree, so a file in another
repository is a step of the dispatcher, the session that runs the `build-part` or
`build-reviewed` skill.

A part whose `sections` cell names `spec` has its spec in the spec-delta format, in
`Evidence/<task file's name>/<part>/spec.md` beside the task file. For such a part, in any
repository, the gate runs `spec-validate.py` on the spec, with the premises on the base commit of
the repository's main checkout. `--no-run` checks the structure only. A premise that needs a
device runs only with `--devices`; without it, the part is `UNMEASURED`, with exit status 2.

It prints one line per part: PASS, MISSING with the labels, INVALID with the number of errors and
the validator's lines below it, SPANS with the repositories, or EXEMPT with the reason. The exit
status is 0 when each checked part passes or is exempt, 1 when a part misses a label, is invalid
or spans two repositories, and 3 when the script failed. It reads the parts table
through `parts-table.awk`. The skills `build-part`, `build-reviewed` and `plan-parts` run it.

## `spec-bundle.py`

`spec-bundle.py` writes the spec bundle of one part: every text of the task file that the part's
builder and critics read, in one file. `julia-builder`, `julia-critic`, `python-builder` and
`python-critic` read the bundle and nothing else of the task file, so a rule reaches them only
through it.

```bash
python3 spec-bundle.py "<task file>" <part> [--out <file>] [--issues-json <file>]
```

The bundle holds the part's `PART` row and the `COLLISION` rows that name it, the sections that
its `sections` cell names, §V and §L, and the sections that §L's two lines **The builder also
reads:** and **The critic also reads:** name. A key such as `§6` names a section, a heading in
italics such as `*Traps*` names a section by its title, and `the preamble of §<key>` names a
section's text up to its first subheading. A key with no heading, such as a T-number, gives each
table row whose first cell is the key, under its table's header. §V and §L end at their next
heading, so a handover filed below §L stays out, and the `PART` row keeps only the state, not the
narration that a state cell gathers over the builds. The key `spec` gives the part's spec in the
spec-delta format, whole, and the header names the spec's directory as `$SPEC`. When
`--issues-json <file>` is given, the bundle appends a compact `## Open issues touching these files`
section with only the open GitHub issues whose cited file path overlaps the part's `**Files**` or
whose `#<number>` is named in the bundled text; when omitted, empty, or matching nothing, no
open-issues section is emitted.

The header lists each section with its line range in the task file, the task file's commit, and
a SHA-256 of the body, which a report names. It prints the path, the line count and the hash, and
one `unresolved: <name>` line on stderr for each name that matches nothing. The exit status is 0
when every name resolves, 1 when one does not or the part is not in the table, and 3 when the
script failed. The skill `build-part` runs it before every spawn of a builder or a critic, and
`plan-parts` runs it on each part before a plan is done.

## `spec-validate.py`

`spec-validate.py` is the strict validator of a part spec in the spec-delta format, which
`skills/plan-parts/spec-format.md` defines: a living spec of the base, a change proposal, a delta
of requirements with WHEN/THEN scenarios, and what stays from the plan.

```bash
python3 spec-validate.py <spec.md> [--repo <checkout> | --base <tree>] [--no-run] [--env NAME=VALUE ...]
python3 spec-validate.py <spec.md> --head <tree> --out <dir> [--env NAME=VALUE ...]
```

It checks the structure by headings, not by substrings: the four sections, SHALL or MUST in each
requirement, a WHEN, a THEN, a `check:` and a `catches:` in each scenario, no block that refers to
another, the files under `$SPEC/`, the mutant table against the `catches:` lines, the base commit,
a `domain:` in each scenario of a requirement that names a reference, and no `git grep` without
`-P` that uses `\b`, `\s`, `\w` or `\d`, which Apple Git ignores. Then it runs each
premise of the living spec on the base: `--repo` exports the base commit with `git archive`. In a
Lake project, it links the checkout's `.lake/packages` into the export and runs `lake build` before
the premises; where the packages or the toolchain do not match the base, it runs no premise and
fetches nothing, and the result is `UNMEASURED`. With
`--head`, it runs each `check:` of the delta on a head instead, and fails a check that changes the
head's `git status`. A check bullet that ends in `(device: metal)` runs only with
`--devices metal`, from a Kaimon session, which has the GPU that the Bash sandbox lacks; elsewhere
it is `not run` and the result `UNMEASURED`. The exit status is 0 on a pass, 2 when a device
or Lake command did not run and everything else passed, 1 on a fail, and 3 when the script failed.
`spec-gate.py` runs it in planning and before a build; the skills `build-part` and
`build-reviewed` run its `--head` form in the gate of every round.

## `known-issues-similar.py`

`known-issues-similar.py` makes a shortlist of open issues that can be duplicates. It reads the
`## Open Issues` section of `CHANGELOG.md` and the whole `KNOWN_ISSUES.md` of each repository in
`Packages/` and `Experiments/`, and splits them into entries.

```bash
python3 known-issues-similar.py --model <name> [--threshold <cos>] [--out <file>]
                                [--pair <repo> <needle> <repo> <needle>] ...
```

It embeds each entry with the local Ollama server (`/api/embed`) and the model `<name>`. Then it
computes the cosine of each pair of entries. A `--pair` names a known pair; the script prints its
rank to stderr. `--threshold` and `--out` go together: the script then writes each pair at or
above the threshold, with both texts, to the file.

It only proposes. A person decides whether a pair is one issue. The script exits with status 1
when Ollama fails, the model is missing, or a `--pair` needle does not match exactly one entry;
it then writes nothing.
No skill or agent calls it.

## `migrate-known-issues.py`

`migrate-known-issues.py` parses `KNOWN_ISSUES.md` files into JSON, syncs the canonical GitHub
labels onto a repository, and files missing entries as GitHub issues without duplicates.

```bash
python3 migrate-known-issues.py parse (--file <path> | --tree <root>) [--out <json>]
python3 migrate-known-issues.py sync-labels --repo <owner/name> [--allowed-owners <owner> ...] [--profile <path>] [--apply]
python3 migrate-known-issues.py file --repo <owner/name> --manifest <json> [--allowed-owners <owner> ...] [--profile <path>] [--apply] [--map-out <json>]
```

- `parse` reads every entry format used in `KNOWN_ISSUES.md` files (`### K<n> ·`,
  `### A/B/C/D<n> ·`, `### KI-<n> ·`, `## KI-<n> ·`, and bullet-less inline-kind
  `## KI-<n> · <kind> · <title>`) with CommonMark fence tracking so inline backtick spans never
  swallow later entries. It normalises annotated and compound `kind` fields into the `kind:*`
  label taxonomy and exits 2 on skipped non-preamble text (including text before the first heading,
  bullets or fences inside an `# H1` preamble, or lone CR line endings), unknown or missing kinds,
  duplicate IDs, or unclosed fences.
- `sync-labels` defaults to dry-run and, with `--apply`, creates or updates the eight canonical
  labels (`kind:defect`, `kind:missing-test`, `kind:dead-code`, `kind:docs`, `kind:upstream`,
  `kind:not-verified`, `kind:found-late`, and `migrated-from-known-issues`) with
  `gh label create --force`.
- `file` defaults to dry-run. It validates each manifest entry ID against the legacy-ID pattern,
  fetches open and closed issues via `gh issue list --state all --limit 1000 --json
  number,title,body` (decoded through `harness.jsonio`, failing loudly if the 1,000-issue ceiling
  is reached), skips entries whose legacy ID already appears as `[<ID>]` in a title or
  `Legacy ID: <ID>` in a body (LF or CRLF), and with `--apply` creates each missing issue via
  `gh issue create --body-file` in a temporary directory. Titles over 200 characters truncate
  cleanly on a word boundary with `…` while the full lead sentence stays in the body. With
  `--map-out`, `--apply` writes `legacy_id -> #number` as JSON.

Both `sync-labels` and `file` validate `<owner>` against `--allowed-owners` (defaulting to
`Profile.org` from the harness profile) before invoking `gh`, exiting 2 with one line on stderr on
any refusal. The `migrate_known_issues_cases` function in `lib/harness/script_cases.py` tests all
three subcommands with fixture files and a stub `gh`. No skill or agent calls it.

## `screen-pdf.py`

`screen-pdf.py` screens PDF files in three stages for text addressed to an AI system, language
model, assistant, or automated reviewer, and prints one TSV row per flagged passage.

```bash
python3 screen-pdf.py [--stage {1,2,3}] [--model <name>] [--no-prefilter] [--ollama-url <url>] [--criterion <text>] <pdf> ...
python3 screen-pdf.py --measure <dataset.json> [--models <name> ...] --out <measurement.md> [--ollama-url <url>] [--criterion <text>]
```

- **Stage 1 (hidden text, deterministic):** extracts each page's text spans with PyMuPDF
  (`pymupdf`, falling back to `fitz`) and flags non-whitespace, non-control spans whose sRGB colour
  is white or near-white (all RGB channels at least 240) or whose font size is below 2 pt.
- **Stage 2 (keyword prefilter, deterministic):** passes on only visible chunks that name a
  language or AI model, an AI, an assistant or addressed/AI agent, a reviewer or referee, or an
  instruction to ignore prior rules. Bare `model` and bare lowercase `ai` are excluded to avoid
  false pass-throughs on scientific prose.
- **Stage 3 (guardian model, local Ollama):** evaluates only chunks from stages 1 and 2 (or every
  chunk with `--no-prefilter`) through Ollama `/api/chat` with `think: false` and `logprobs: true`,
  computing the `yes` probability from the decision token's log-probabilities against the custom
  criterion.

Each report row holds six tab-separated columns: citation key, page number, passage (at most 300
characters), stage (`1`, `2`, `1+3`, `2+3`, or `3`), probability, and model version; ASCII C0 and
DEL control characters, tabs, and newlines in any field are replaced and whitespace runs are
collapsed to single spaces. `--stage 1`, `--stage 2`, and `--model <name>`
select the stages and model (`granite4.1-guardian:8b` by default). `--measure` runs each model with
and without the prefilter in a fresh cold process on a labelled JSON dataset and writes a Markdown
report with per-chunk false alarms, seeded hits (`white_type_pdf` seeds score Stage 1 hidden chunks
only), time per chunk, and a one-line verdict against the false-alarm (`< 1%`, failing when zero
random chunks reach stage 3) and hit (`> 90%`) bounds.

The script enforces local-only operation by refusing any Ollama URL outside `http://localhost`,
`127.0.0.1`, or `[::1]` before opening a connection, connects directly without proxy redirection,
never modifies any PDF or `metadata.json`, and exits 0 even when passages are flagged (exit 2 on
usage errors or refusals). The `screen_pdf_cases` function in `lib/harness/script_cases.py` tests
all three stages, refusals, `logprobs` parsing, and `--measure` using synthetic PDF fixtures,
stub `pymupdf` and `fitz` modules, and a local stub Ollama transport. No skill or agent calls it.

## `startup-tokens.py`

`startup-tokens.py` measures the size of the context at the start of each session. It reads the
transcripts below `~/.claude/projects/`.

```bash
python3 startup-tokens.py            # the last 7 days
python3 startup-tokens.py --days 30
```

For each transcript it takes the usage of the first API call: the total input, the cache read
and the cache write. That call includes the first prompt. It groups main sessions by entry point,
and sub-agents by agent type and entry point, and prints the medians. It changes no file. No
skill or agent calls it. For the token use after the start, use `session-tokens.py`.

## `session-tokens.py`

`session-tokens.py` shows where the tokens go inside a session. It reads the transcripts below
`~/.claude/projects/` and changes no file.

```bash
python3 session-tokens.py            # the last 7 days
python3 session-tokens.py --days 30
```

It prints four reports:

1. The size of the context per API call, in bands, with its cost in input-token equivalents.
2. The tool results by tool, with the cost that each result carries in the later calls.
3. Waste patterns: a whole-file read of a file that the session read before and did not edit; a
   shell command repeated with the same output; a call repeated after an error; a run of errors.
4. The compactions.

It estimates the tokens of a tool result at 3.5 characters per token. The usage figures come from
the API. No skill or agent calls it. For the context at the start, use `startup-tokens.py`.

## `gh-token.py`

`gh-token.py` runs gh with the token of the repository's owner. `harness install` copies it to
`~/.local/bin/gh`, mode 755, with the launcher `agentbox`; where `~/.local/bin` comes before the
real gh on the `PATH`, the command `gh` runs the wrapper. It takes gh's own arguments
([The forge tokens](sandbox.md#the-forge-tokens)).

It finds the owner, in this order:

1. The command's own argument. For `gh api`, the segment after `repos/`, `orgs/` or `users/` of
   the first argument that starts with one of them, with or without a leading `/`, where that
   segment is an owner's name; a placeholder such as `{owner}` or `:owner` names none. For any
   other command, the argument after the group and the command, as in `gh pr view <argument>`,
   where it does not start with `-`: a URL names its host and its first path segment, and for
   `gh repo …` only, `OWNER/REPO` and `HOST/OWNER/REPO` name an owner too. Elsewhere `OWNER/x`
   can be a branch.
2. The value of the last `-R` or `--repo` before a `--` whose reading is certain (`OWNER/REPO`,
   `HOST/OWNER/REPO` or a URL): `-R V` and `--repo V`, where a bare `-R` or `--repo` is always the
   flag, and `-RV`, `-R=V` and `--repo=V`, where the argument before is not a flag without `=`.
3. `GH_REPO`.
4. The owner of the remote `origin`.

The wrapper does not know which of gh's flags take a value, so it reads `-R` from no other
argument that gh may read as `-R`: `-RV`, `-R=V` or `--repo=V` after a flag without `=` (the
value of `-b` in `-b -RV`), a cluster of letters with an `R` after its first letter (`-nR V`,
`-nRV`, or `-tRelease`, the title `Release`), and every form after the first `--`. Where the
command's own argument names no owner and such an argument after the last certain `-R` names a
repository of another host or owner than the one that the wrapper finds, compared without case,
the wrapper refuses. Such an argument whose value names no repository, as `elease` of
`-tRelease`, counts for nothing: gh would refuse that value as the value of `-R`.

Where `AGENTBOX_GITHUB_TOKENS` is set, as `agentbox` sets it, the wrapper reads no store file.
`agentbox` exports the variable beside the `http.<url>.extraHeader` entries of git's
configuration that give git the same tokens ([The forge tokens](sandbox.md#the-forge-tokens)).
The value holds items `<owner>=<token>` joined by white space, and the token is that of the
owner's item, the owner compared without case, else that of the item named `default` exactly,
else none; an empty value holds no item, and of two items of one owner the first counts. Where
the variable is not set, it reads `~/.config/research-harness/forge/github.com/<owner>.store`,
the name compared without case, as GitHub compares it, else `default.store`, and the token is the
password of the file's line. It sets `GH_TOKEN` to the token and removes `GITHUB_TOKEN`. Then it
runs the first `gh` on the `PATH` that is an executable file, whose resolved file is not the
wrapper, and whose bytes are not the wrapper's, with the same arguments, and exits with its
status. A host other than `github.com` gets no token: in `--hostname` in any argument, also after
a `--`, in a non-empty `GH_HOST`, in the command's own argument, in `-R` or in `GH_REPO`; an
`origin` of another host names no owner. With no token it removes `GH_TOKEN`, `GITHUB_TOKEN`,
`GH_ENTERPRISE_TOKEN` and `GITHUB_ENTERPRISE_TOKEN` and sets `GH_CONFIG_DIR` to a new empty
directory, so gh reads no stored login either, and removes the directory when gh ends. With a
token, the caller's `GH_CONFIG_DIR` stays. A host other than `github.com` in `--hostname` or
`GH_HOST` skips owner selection and its repository ambiguity check.

Absolute `gh api` endpoints must use HTTPS on `github.com`, `api.github.com`, or
`uploads.github.com`, with the default port or explicit port 443 and no credentials in the
URL authority. The wrapper refuses other absolute endpoints before looking up a token or
starting gh. Relative endpoints continue to use the normal token selection.

It exits with status 2 and one line on stderr, and runs nothing, on either refusal above, on a store
file that it cannot read or whose line holds no password, on an item of `AGENTBOX_GITHUB_TOKENS`
that is not `<owner>=<token>` with both not empty, with a line that names the variable and no
value, and when the `PATH` holds no gh but the wrapper. It uses the standard library only, and
runs on Python 3.9 or later, the `python3` of macOS. The `gh_token` cases of
`lib/harness/script_cases.py` run it with a stub gh in scratch homes.

## `sealed.py`

`sealed.py` runs gh, glab and git with the user's own broad tokens, which only the user decrypts,
with Touch ID or the Mac's password. It is one script with three names, and the base name of the
path that it runs as chooses what it does:

```bash
ghx <the arguments of gh>
glabx <the arguments of glab>
git-credential-sealed <name> https://<host> <action>
```

A secret is the file `~/.config/research-harness/sealed/<name>.age`. The first `age` on the `PATH`
decrypts it with `age -d -i ~/.config/research-harness/sealed/identity.txt <file>`. The identity
is one of `age-plugin-se` in the Secure Enclave, so each decryption asks for Touch ID. The plain
text is the one line `https://<user>:<token>@<host>` of git's `credential-store`, with the user and
the token percent-decoded. The decryption has a time limit of 120 s; past it the script stops
`age`. A Ctrl-C reaches `age`, gh and glab, and the script waits for them.

- **`ghx`** decrypts the secret `github`, whose host must be `github.com`. It runs the real gh
  with the same arguments: the first `gh` on the `PATH` that is an executable file and does not
  start with `#!`, so the wrapper `~/.local/bin/gh`, a script, is skipped. gh gets `GH_TOKEN`, the
  secret's token, and a new empty `GH_CONFIG_DIR`, which ghx removes when gh ends. `GITHUB_TOKEN`,
  `GH_HOST`, `GH_REPO`, `GH_ENTERPRISE_TOKEN` and `GITHUB_ENTERPRISE_TOKEN` are removed, so no
  variable of the caller chooses the host. gh sends `GH_TOKEN` to `github.com`, to a subdomain of
  `ghe.com` and to `github.localhost`; only an argument or a git remote of the working directory
  chooses among them.
- **`glabx`** decrypts the secret `gitlab` and runs the first `glab` on the `PATH` with the same
  arguments. glab gets `GITLAB_TOKEN`, the token, `GITLAB_HOST`, the secret's host, and a new empty
  `GLAB_CONFIG_DIR`, which glabx removes when glab ends. `GITLAB_ACCESS_TOKEN`, `OAUTH_TOKEN`,
  `GITLAB_URI`, `GL_HOST`, `GITLAB_API_HOST` and `GITLAB_REPO` are removed: glab sends a token
  from the environment also to the host of `GITLAB_REPO` and to each host of its configuration.
  `GLAB_API_PROTOCOL`, `API_PROTOCOL`, `GLAB_SKIP_TLS_VERIFY`, `SKIP_TLS_VERIFY`, `GLAB_CA_CERT`
  and `CA_CERT` are removed too, so no variable of the caller sends the token in clear text,
  without a TLS check, or under a CA of its choice.
- **`git-credential-sealed`** is a git credential helper. git runs it for the line
  `credential.https://<host>.helper = sealed <name> https://<host>`, and appends the action. For
  `get` it reads the request on stdin. Only where the request's protocol is `https` and its host
  is the URL's host, compared without case, does it decrypt the secret `<name>`. The secret's host
  must be the URL's host too. It then writes `username=<user>` and `password=<token>` on stdout.
  For any other action, or another protocol or host, it reads stdin, decrypts nothing and writes
  nothing, with exit status 0. So git can neither store nor erase a sealed secret, and a git
  operation on another remote asks for no Touch ID.

`ghx` and `glabx` exit with the status of gh and glab, or with 128 and the signal's number where a
signal ends it. Each refusal exits with status 2 and one line `sealed: …` on stderr that names its
cause, and runs no gh or glab:

| cause | the line names |
|:--|:--|
| the secret is no file | the file |
| no `age` on the `PATH` | `age` and the file |
| `age` does not start, fails, or runs past the time limit | `age`, its status or the limit, and the file; for a failure also age's last `age: error:` line, else its last line that is not empty |
| `age` prints no UTF-8 | the file |
| the plain text is not one line `https://<user>:<token>@<host>`, with no path, query or fragment and no control character in the user or the token | the file |
| the secret names another host than `github.com` for `ghx`, or than the URL's for the helper | the host |
| no `gh` that is no `#!` script, or no `glab`, on the `PATH` | the program |
| the `gh` or `glab` that the script finds does not start | its path |
| the helper gets other than 3 arguments | the count |
| a name that is not letters, digits and `-`, or that starts with `-` | the name |
| a URL other than `https://<host>`, with no user, path, query or fragment | the URL |
| a base name that is none of the three | the base name |

The token is in no argument, file or message. The script uses the standard library only, and runs
on Python 3.9 or later, the `python3` of macOS. The `sealed` cases of `lib/harness/script_cases.py`
run it with a stub `age`, gh and glab in scratch homes; no case runs a real `age` or asks for Touch
ID.

## The audit scripts

The scripts in `scripts/audit/` measure the harness over a window of time: where the tokens go,
how the builder-critic loop converges, and which failures it has. They read the transcripts of
Claude Code, of OpenCode and of oh-my-pi, not those of Antigravity, and change no source file. No
skill or agent calls them. Run them from the directory that is to hold the tables.

```bash
julia --startup-file=no -t 8 scripts/audit/transcripts.jl . --from 2026-10-02T00:00:00Z --to 2026-10-16T00:00:00Z
julia --startup-file=no scripts/audit/report.jl .
julia --startup-file=no scripts/audit/sample.jl . <seed> 40
julia --startup-file=no scripts/audit/taxonomy.jl <lines-dir>
scripts/audit/crosscheck.sh 2026-10-02T00:00:00Z 2026-10-16T00:00:00Z
julia --startup-file=no -t 8 scripts/audit/instructions.jl . <lines-dir> --from 2026-10-02T00:00:00Z --to 2026-10-16T00:00:00Z \
    --harness <checkout> --tree <dir> --claude-md <root> --notes <dir>
julia --startup-file=no scripts/audit/citations.jl instructions.tsv --kind agent --root <dir> --tools tools.tsv
julia --startup-file=no scripts/audit/tense-lint.jl instructions.tsv --kind agent
```

- `transcripts.jl` writes one row per run to `runs.tsv`: a main session or a sub-agent, with its
  agent type, model, effort, tokens by kind, input cost, first-call context, tool calls, wall time,
  verdict, task file, part, pull requests, skills, the rules that loaded on a read, and the cache
  rewrites after a pause. It also writes the tool calls per run, the 500 largest tool results, and
  the prompt and report of each run of a loop agent. Only records with a timestamp in the window
  count.
- `report.jl` reads those tables and writes the reports: tokens per part and part tier, critic
  rounds to a PASS, the advisor and arbitrator calls, the largest tool results, the first-call
  context per agent type, and the cache rewrites. It also writes a GraphQL query for the loop's
  pull requests. `gh` reads a token that the Claude Code sandbox denies to a script, so the query
  runs as a command of its own, and its output goes into `prs.tsv`; the script's header gives the
  command. With `prs.tsv`, the
  reports add the state, the commits after opening and the failing checks of each pull request.
- `sample.jl` draws a sample of parts, seeded by a SHA-256 hash, so the draw does not depend on the
  Julia version. It writes one dossier per part for a reader.
- `taxonomy.jl` counts the failure lines that the readers return: by class, by stage, by the file
  that could prevent the failure, and by reason.
- `crosscheck.sh` computes two totals of `transcripts.jl` again with `jq`, on a path that shares
  no code with it: all context tokens, and the cache reads of the `julia-builder` runs.
- `instructions.jl` writes `instructions.tsv`, one row per instruction file: the agents, skills,
  rules, commands and global files of a harness checkout, the tree's instructions and rules, every
  `CLAUDE.md` below a root, the pages below an evidence directory, and every memory file. Each row
  gives the tokens at 3.5 characters each, when the file loads, the runs that loaded it in the
  window, and the failure classes whose lines cite it. A load is a record in `runs.tsv` (agent
  type, Skill call, rule or `CLAUDE.md` on a Read) or in a Claude Code transcript (the
  `instructions` record at the start of a run, a Read of the file, a slash command). It prints the
  table, the totals per kind, the files that no run loaded, and the files that loaded and that no
  failure line cites.
- `citations.jl` reads the rows of `instructions.tsv` and checks what each file cites in a code
  span, a fenced shell block or a link: a path exists, a command is an executable, a long flag is
  in the help of its command or in the source of its script, a tool name is one that a run called,
  and an agent or skill name is in the table. It prints the citations that do not resolve.
- `tense-lint.jl` reports each word of `rules/instruction-files.md` that dates a text or tells its
  history (*now*, *as of*, *no longer*, *since* a date, and the others), outside code, quotations
  and mentions, with `file:line`. It skips a `CHANGELOG.md`, and exits 1 on a hit.

Output tokens are not in the cost. A transcript writes one API message as several records, and
only the last one holds the full output count, so a sum of output is complete only where the
column `out_complete` is near 1.

## `probe-agentbox.py`

`probe-agentbox.py` is the probe battery of the CLI frontends under `agentbox`. The user runs it
from a plain terminal on macOS, or on Linux, where it runs only F1 and F4; a session never runs
it:

```bash
python3.14 ~/Research/Harness/scripts/probe-agentbox.py [--out DIR] [--timeout S] [--no-model] [FRONTEND ...]
```

By default it writes its report below `~/Research/.scratch/agentbox-probes/`, where a session
reads it. No skill or agent calls it. It runs each probe under `srt` with its own environment and
three variables that `agentbox` exports too: `GH_CONFIG_DIR` and `GLAB_CONFIG_DIR`, the empty
directories `gh` and `glab` below `<out>/run/<frontend>`, in place of the caller's values, and
`GIT_TERMINAL_PROMPT=0`. *The probe battery* of [The srt settings](sandbox.md) describes the
probes, the verdicts and the report.

## `julia-update.jl`, `julia-update-server` and `julia-update-test.jl`

`julia-update.jl` keeps the Julia installation, the default environments and the Kaimon MCP
server current. It runs four steps in order:

1. `juliaup update`.
2. `Pkg.update()` in the default environment of each installed `X.Y` channel, then in the
   installed harness environment.
3. `Pkg.Apps.update("Kaimon")`, then a check that Kaimon loads.
4. A check of the Kaimon server. When the server runs from a Julia binary that `juliaup`
   deleted, the job restarts it. It reports any other reason for a restart, and does not restart.

The header gives no command line. A job of the service manager runs the installed copy in
`~/.local/bin/` each day, not the copy in the checkout:

```bash
~/.juliaup/bin/julia --startup-file=no ~/.local/bin/julia-update.jl
```

The script runs on macOS and on Linux, and stops with an error before the first step on any other
system. It finds each tool on the `PATH`, which the job fixes. The two systems differ in five
places:

| | macOS | Linux |
|:--|:--|:--|
| the job | launchd, `launchagents/julia-update.plist` | `systemd --user`, the unit `julia-update.service` |
| the binary of the Kaimon server | the first name that `lsof -d txt` lists for the process that `lsof` finds on port 2828 | the link `/proc/<pid>/exe` of that process, without its ` (deleted)` suffix |
| the restart of the server | `launchctl kickstart -k gui/<uid>/<launchd_prefix>.kaimon` | `systemctl --user restart kaimon.service` |
| the notification, and the log that it names | `osascript`; `~/Library/Logs/julia-update/` | `notify-send`; `journalctl --user -u julia-update.service` |
| the runs | one run of the four steps | `julia-update.jl` runs steps 1 to 3 under `bwrap`, then `julia-update-server` step 4 and the alerts, outside it |

On Linux the unit's `ExecStart` runs `julia-update.jl`, steps 1 to 3, the update phase, under
`bwrap` through `jobbox`, where the job sees no other process, no service manager and no session
bus. That phase writes its failures, the Kaimon versions before and after the update, any changed
Kaimon dependencies from `Manifest.toml` and the `Sys.BINDIR` of the default release into
`~/.cache/julia-update/state`, one `key=value` per line.
The unit's `ExecStopPost` then runs the installed copy of `julia-update-server` outside `bwrap`,
a POSIX `sh` script that runs no Julia, because the jobs write the depot and the releases. Its
`PATH` is the physical path of each absolute entry of the unit's that resolves, without each one
at or below the physical home or at or below the physical target of a link directly in the home,
which the jobs write. A home that does not resolve leaves the `PATH` empty.
It reads the state as data, removes the file, runs step 4 and sends the alerts, and reports the
update phase as failed when the file is missing, as after an `ExecStart` that failed before the
update phase began. `julia-update.jl` itself loads only the standard library of its release: its
first lines set the load path to `@stdlib` and drop every depot outside the release, because the
jobs write `~/.julia`. The variable `JULIA_UPDATE_SYSTEM`, `Darwin` or `Linux`, takes the place
of the system's own name, so that the cases of `lib/harness/jobsandbox.py` run the update phase of
Linux on macOS.

On macOS the script reads the profile key `launchd_prefix` for the label of the Kaimon job (see
[Profile](../profile.md)); on Linux it reads no profile. A failure or a restart that is due also
shows a notification. Without the notifier on the `PATH`, the log line is the only report. When
no `lsof` is on the `PATH`, the server check fails and the job restarts nothing. On macOS the
check also fails when `lsof` cannot start or lists no binary. It does not use `ps`, because the
job's profile refuses the exec of the setuid `/bin/ps`. A restart that fails is a failure, with
its output in the log, and so is a restart with no service manager on the `PATH`. The script,
and on Linux the server phase, exits with status 1 when a step fails.

`julia-update-test.jl` runs the script on a fixture home with stubs of every tool it calls, on the
system it runs on (`julia --startup-file=no julia-update-test.jl`); on Linux each case runs the
update phase and then `julia-update-server`, as the unit does. On macOS the `lsof` stub hands the
read of the server's binary to the real `lsof`, which reads a deleted binary of a stand-in that
the test starts. CI runs it on Linux.
