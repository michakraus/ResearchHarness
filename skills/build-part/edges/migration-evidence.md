# A migration of tests or of text — evidence

Full mechanisms, remedies, and attributions for `migration.md`. Search by ID (`[MG-NN]`).

- **[MG-01]** a page sentence, or a decided edge, that has `@docs` render a name which moved to another package:
  Documenter keeps only docstrings defined in a module listed in `makedocs(modules = …)`, and adding
  the owner to `modules` makes `missing_docs` cover every one of its docstrings; link to the owner's
  manual instead, and check any claim about a block with
  `Documenter.DocSystem.getdocs(binding, Union{}; modules = [the package])` (M10 verify 2, the plan that
  simplifies the optimiser package and the learning package)
- **[MG-02]** a `[compat]` bump of a dependency whose docstrings the manual renders through `@docs` or
  `@autodocs`: the new version's docstrings bring their own `@ref` links, and a target that the
  manual does not render fails the build where `:cross_references` is a hard error, while the
  suite stays green. Check the pull request's Documentation workflow on such a head (or build the
  docs in any session other than `julia-builder`), and link to the owner's manual through
  `InterLinks` and an explicit `ExternalFallbacks` entry with `automatic = false`, not through
  more `@docs` entries, which pull in the owner's API link by link (R2 verify 2, the plan that adds
  order and stability diagnostics to the tableau package)
- **[MG-03]** a set of lines that the spec defines by greps: the same fact also stands as a code literal
  (`claude`, `opencode` and `omp`), in another word order ("OpenCode and oh-my-pi" alone), and
  across a line break, and no grep sees those; read each page for the fact itself (G4 round 1,
  *Add the Antigravity frontend*)
- **[MG-04]** doctests in the manual pages, not only in the docstrings
- **[MG-05]** a tolerance or an API that answers on the session's Julia and not on the `[compat]` floor:
  `eps(::Type{ComplexF32})` returns a value on 1.13 and raises a `MethodError` on 1.12, so a device
  test that uses it errors in CI's `min` job while every local run is green (J round 1 and verify 2,
  *Design the solver package*). Run the floor once per part, and write `eps(real(T))` wherever `T`
  may be complex.
- **[MG-06]** a new `test/Project.toml` that makes `Pkg.test()` write a `test/Manifest.toml` the
  `.gitignore` does not name
- **[MG-07]** a renamed file whose old name stays in a comment under `src/`, `ext/` or `scripts/`
- **[MG-08]** a relative path in a document that moves to another depth, such as a README that goes one
  directory deeper: the path resolved from the old place and names nothing from the new one, and
  a fix that drops the `../` is still wrong. Resolve every relative path of a moved file from its
  new place with `test -e` (B2 round 1, the move of a bibliography tree)
- **[MG-09]** a removal of every citation of a directory, checked by its path only: a citation by the bare
  file name (`Loop-Benchmark.md`) or of a page in a subdirectory (`settings/settings.json.md`)
  survives; grep for the file name of every page below the directory (P6, *Publish the harness as
  ResearchHarness*)
- **[MG-10]** a CHANGELOG entry that states more than the change, or rewrites an old entry
- **[MG-11]** an entry that the source already marks closed or withdrawn (planning, *Move the open issues*)
- **[MG-12]** an entry longer than the one-sentence field of the target form (planning, *Move the open issues*)
- **[MG-13]** a generated copy of the source that `.gitignore` names, such as `docs/src/releasenotes.md`
  (planning, *Move the open issues*)
- **[MG-14]** a stale copy of the source under `.worktrees/` or `.claude/worktrees/` (planning, *Move the open
  issues*)
- **[MG-15]** a local path, such as `Tasks/…`, inside the moved prose (planning, *Move the open issues*)
- **[MG-16]** a value on `origin/main` that a plan-wide rule would rewrite, such as an existing `[compat]`
  bound in `test/Project.toml`. The default answer: the rule reaches only what the part adds or
  moves. In a `[workspace]` the test bound also holds the versions that the tests resolve, so a
  wider bound changes what CI runs (M5 and M1, *Unify the test suites*)
- **[MG-17]** a removed `test/` or `docs/` bound that was narrower than the root's: the tests now take what
  the root admits, a newer release or the root's floor. Only a fresh resolve with no
  `Manifest.toml` shows it, because a worktree's ignored manifest pins the old versions; pin the
  root's floor as well (R16 and A4, *Unify the test suites*)
- **[MG-18]** a floor raise whose `test/` or `docs/` environment needs a package that releases in a later
  gate: the environment cannot resolve, and a required check such as `Doctests` that
  instantiates it goes red. Read the required checks and each environment's deps before the
  gate order is fixed; two packages that need each other's release form a cycle that only a
  bypass merge or a temporary `[sources]` pin breaks (W2, *Make the base package's stubs public*)
- **[MG-19]** **a floor raise past the registered `julia` range of a test-only floor:** a port raised
  `[compat] julia` from 1.12 to 1.13, and `test/Project.toml` kept `JET = "0.10.1, 0.11, 0.12"`.
  The registry admits JET 0.10 and 0.11 on Julia 1.12 only, so on 1.13 the Downgrade job's
  `forcedeps` check resolved 0.12.0 and failed on the floor 0.10.1. The suite, the critics and
  every other job passed, because they resolve the newest version. Read each floor of the root,
  `test/` and `docs/` environments against the registry's `julia` range of that floor version
  (`tar -xOf <tarball> <L>/<Pkg>/Compat.toml`), and raise each excluded floor to the first series
  the registry admits (NI1, the gate after the finish, *Port the solver consumers to the solver
  package*)
- **[MG-20]** a test cut to bring CI jobs under their time limit, judged by one testset's share: the local
  share differs from the share on the slowest runner, so a local bound on the whole file misses,
  and with the dominant testset cut the rest of the suite still fills the job. Read the whole
  job's time on each runner of the last CI run, and sum the testsets before the cut one, before
  the spec sets its bound (P, *Revive the multisymplectic package*)
- **[MG-21]** a floor raise that moves the CI `min` job onto a Julia where a timing check goes red, such as
  Aqua's 30 s persistent-tasks limit while a Makie extension precompiles on 1.11: run the quality
  tests on the new floor itself, not only on the newest Julia (W3, *Make the base package's stubs
  public*)
- **[MG-22]** a removal of code from a package: a helper whose only callers the removal deletes stays behind
  as dead code, such as a script utility's functions. Grep each function of every file that lost
  a caller, with `git grep -w` (E finish, *Move the Hamiltonian and Lagrangian networks*)
- **[MG-23]** a removal checked by a name grep: a sentence that still claims the removed thing through a
  citation key alone, such as `[greydanus2019hamiltonian](@cite)` among the package's
  architectures, which no name pattern matches (E round 1, *Move the Hamiltonian and Lagrangian
  networks*)
- **[MG-24]** a removal of one of two routes to one server: a case of the removed route counted as covered by
  a case of the kept route that runs only in this process or as a unit call, so the check through
  a real server is lost, such as a 70 KiB request to a real broker over the removed Unix socket,
  whose only TCP twin was an in-process case. For each removed case, name the kept case that runs
  the same request through a real server, and port the case where none does (W3 round 1, *Reach
  the worktree broker under agentbox on Linux*)
- **[MG-25]** a *Tests catch* item that names a check outside the mutant's domain, such as a reachability
  test that walks only `test/` named for a file left in `src/`: run the named mutant against the
  named check while the spec is written (E round 1, *Move the Hamiltonian and Lagrangian networks*)
- **[MG-26]** a floor raise that moves the CI `min` job onto a Julia whose LLVM crashes on an architecture the
  local machine lacks, such as LLVM 16 on x86_64 aborting on a vectorised `BFloat16` conversion on
  1.11 while every aarch64 run passes: a local suite on the floor cannot show it, so the PR's `min`
  job on each runner architecture is the check, and a red `min` after a PASS is read before the
  part is called done (X, *Make the base package's stubs public*)
- **[MG-27]** a floor raise under an `[Unreleased]` heading that holds an earlier bullet naming the old floor
  value: the new bullet makes the old one false. Read the whole unreleased section, not only the
  added bullet (W3 of the integrators' base package, *Make the base package's stubs public*)
- **[MG-28]** **a floor raise that makes a `KNOWN_ISSUES.md` entry false:** an entry of kind `upstream`
  describes the behaviour of the old floor version. The integrators' base package 0.7.5 asserts the
  concrete `SolverStatus{R}` of a step, so an entry that says the step "infers the abstract
  `SolverStatus`", measured on 0.7.4, became false when the floor became 0.7.5. For each `upstream`
  entry that names the raised package, read the entry against the new floor's source, or measure
  it again (NI2c, *Port the solver consumers to the solver package*)
- **[MG-29]** a shrunk exception list whose members are still described away from the list: a printed
  message that gives one reason for every member, or a template header that counts or names
  them. Grep the tool's output strings and the installed templates, not only the comments beside
  the list (W, *Collect the TikZ figures in the figure repository*)
- **[MG-30]** a `main` that changes a file the branch moves: on a rebase, rename detection carries main's new
  hunk into the moved copy, where its relative `include` no longer resolves, and main's new
  comments name the old path. Read `git diff <base> origin/main` for each moved file before the
  finish round (E, *Faster test suites for the learning package and the optimiser package*)
- **[MG-31]** an earlier `[Unreleased]` bullet that quotes a time or a count the change supersedes, such as
  "takes 218 s" for a sweep the part cuts (D, *Faster test suites for the learning package and
  the optimiser package*)
- **[MG-32]** a plan whose collisions row allows a shared `CHANGELOG.md` "added lines only", while the part's
  move makes earlier `[Unreleased]` sentences false: the plan row and the changelog rule then
  contradict each other, and the builder can keep neither. Decide it in the spec: in-place
  corrections of the sentences the move makes false, inside the base's `[Unreleased]` section only,
  with a list of the stale phrases (base finds each, head none) and a range guard over the
  `git diff -U0` hunk headers (C round 1, *Make the test suites fast without losing scrutiny*)
- **[MG-33]** a name that a case-sensitive search misses, such as an organisation in lower case inside a
  host name: search the names with `-i` (D3, *Unify the agent configuration*)
- **[MG-34]** a rewritten line that removes the only introduction of a term, while a later line that no
  search finds still uses it, or still states the fact the rewrite moved (D3, *Unify the agent
  configuration*)
- **[MG-35]** a removed message that told the user to do something, such as a warning to export a variable:
  the same instruction lives on in a note of another repository, which the part's grep does not
  reach (I round 1, *Unify the agent configuration*)
- **[MG-36]** a sister page of the one the part fixes, with the same instruction: grep every page in the
  *Files* domain for the old path, not only the page the plan names (D3, *Unify the agent
  configuration*)
- **[MG-37]** a claim about another tool's history, such as "the first release with X", written from memory
  or copied from older prose: the floor can be right while the reason is wrong. Read the release
  notes, and cite them beside the claim (F1, *Publish the harness as ResearchHarness*)
- **[MG-38]** a CHANGELOG entry for moved text that says "only" some sentences changed, while the move also
  adds headings or a linking sentence: a reverse pass of the oracle, which looks up each block of
  the new pages in the old text, lists every new block (F2, *Publish the harness as
  ResearchHarness*)
- **[MG-39]** a table column whose cells follow two rules, such as a *read by* column where one row counts
  a subcommand that reads the example profile and the other rows do not: trace what each
  subcommand reads, per source, and compare every row (F3, *Publish the harness as
  ResearchHarness*)
- **[MG-40]** a page that says what a subcommand does from its name, not its code: the skip conditions, the
  extra files it writes and the files it deletes are missing. Read the subcommand's body, not its
  help line
  (F3, *Publish the harness as ResearchHarness*)
- **[MG-41]** a security page that says a mechanism stops a write, while a command outside the sandbox, an
  excluded command, bypasses every list of the sandbox; and a rule for "outside the sandbox"
  that leaves out a condition, such as no redirection to a file (F3, *Publish the harness as
  ResearchHarness*)
- **[MG-42]** a command block of a setup page that calls a subcommand with a relative path, such as `harness
  render systemd/<unit>`: it works only from the checkout, and with a redirect it writes an empty file
  from any other directory. Follow the page from its top and run each block in the directory that
  the steps before it leave (F4, *Synchronise the machines with chezmoi*)
- **[MG-43]** a clause that expects a framework feature, such as an edit link, on a layout that drops it,
  such as VitePress's home layout: build the page and grep the output for the feature (J2b,
  *Publish the harness as ResearchHarness*)
- **[MG-44]** a check that reads its input from a container, such as `<main>`, that one page lacks: the check
  then skips that page in silence. Fail on an empty container (J2b, *Publish the harness as
  ResearchHarness*)
- **[MG-45]** a page that maps components to the places they serve, written from each component's main use:
  a component whose source names a second place is missing there. Derive the map from every
  place that each source names, by script (J5, *Publish the harness as ResearchHarness*)
- **[MG-46]** a clause that sets a size bound which a layout library cannot meet for the largest input:
  measure the largest graph with the library while writing the spec (J2c, *Publish the harness
  as ResearchHarness*)
- **[MG-47]** a graph whose edge labels a layout library places in a band beside the edges: a label nearer
  another edge than its own reads as that edge's. Check that each label's own edge passes
  through it (J2c, *Publish the harness as ResearchHarness*)
- **[MG-48]** a reworded error message in an upstream package: a consumer's `@test_throws` matches the old
  text by substring, so the consumer's suite goes red while every upstream test passes. In a part
  that must not change a value, keep the message and record the wording in `KNOWN_ISSUES.md`; grep
  each consumer's tests for the old substring before a rewording (N2b, *Simplify the optimiser
  package and the learning package for 0.9*)
- **[MG-49]** a fixture a nested `@testset begin` block assigns inside an enclosing `@testset for`: it assigns
  the *outer* variable, so every later testset reads the new value, and an expected value built from
  it can turn vacuous — a Lorentz acceleration whose field a preceding testset has already set to
  zero reads `[0, 0, 0]` and the assertion holds whatever the code does. Bind the nested block's
  field to its own name, or with `local`, and assert that the expected value is not itself zero
  (P13 verify 2, *Rewrite the reduced basis packages*)
- **[MG-50]** a new entry that copies the form of the file's older entries instead of the house rule: where a
  `KNOWN_ISSUES.md` uses `## KI-<n> · kind · problem` with prose, a new entry still takes
  `### K<n> · <problem>` and the four bullets, and takes the next `K<n>` that the known-issues
  rule gives, never the older scheme (P10 and P29, *Rewrite the reduced basis packages*)
- **[MG-51]** a new `KNOWN_ISSUES.md` number that `main` or an open pull request takes while the branch is open:
  the file says IDs are never reused, so the branch's entry reuses an ID on merge and the two
  entries conflict. Read the highest `K<n>` of `origin/main` and of the open pull requests' changes
  before the finish round, and merge `main` as a new commit, because a rebase needs the force-push
  (A verify 2 and finish, *Implement multi-modal symplectic autoencoders*)
- **[MG-52]** a `KNOWN_ISSUES.md` entry numbered after the highest ID *in the file*: an ID that one commit added
  and a later one removed is absent from the file and still taken, so the next entry goes above the
  maximum the file's history used. `git log origin/main -p -- KNOWN_ISSUES.md |
  grep -oE '^[-+]### K[0-9]+'` lists every ID the history used, removed ones included (P50 round 1a,
  *Rewrite the reduced basis packages*)
- **[MG-53]** a fix that rewrites a comment about dispatch from a critic's sentence, not from the methods: a
  subtype such as `Manifold <: AbstractMatrix` makes "an array" false. Write the comment from the
  method table (G10 verify 2, *Simplify the optimiser package and the learning package for 0.9*)
- **[MG-54]** a rewritten comment whose *other* clause still states the old behaviour: the round removed the
  history phrases and left "whose two element types are free" beside a bound of
  `T1 <: Union{T, Integer}`, which the fix's own grep for history phrases cannot see. Write every
  clause of a rewritten comment from the method table, and grep the claim's own words as well as the
  history (M2 verify 2, *Simplify the optimiser package and the learning package for 0.9*)
- **[MG-55]** a comment that says nothing calls a function, in the file that the part now makes its caller: the
  header claimed "nothing in the package, the tests or the scripts called it", and the finder's grep
  over `src/` and `ext/` never reaches a `test/` header. Read the header of a test file the part
  gives its first caller, or of the file whose prose the part rewrites (M2 verify 2, *Simplify the
  optimiser package and the learning package for 0.9*)
- **[MG-56]** a moved table marked with the version of the commit that first wrote its cells, while a later
  commit measured them again on a newer dependency: name the last measurement. `git log -S` on a
  cell finds the last change of the value, not the last run that reproduced it (G10 round 1b,
  *Simplify the optimiser package and the learning package for 0.9*)
- **[MG-57]** a moved block whose own directional reference — "the table above", "the section below" — points
  at the neighbours it had before the move: the verbatim-move rule keeps the words and makes the
  direction false, and a byte-comparison of the moved block calls that move correct. Read the
  directions a moved block carries, and re-point the phrase with the plan's leave (P18 round 1c,
  *Rewrite the reduced basis packages*)
- **[MG-58]** a decided convention that the part must state in prose, such as a quantity's relation to the
  figure a reader knows it from: a docstring clause is a clause, and a fix builder that reads the
  `Done when` checks as the only deliverable skips it while every code check passes. Grep the
  decided block's own words in the files that *Files* names, and assert them from a test, so the
  verdict does not rest on reading the docstring (P38a verify 2, *Rewrite the reduced basis
  packages*)
- **[MG-59]** a mutant whose `from` calls a local that the mutant's own `to` defines later, or never: the
  harness reports VALID and CAUGHT, but the kill is the `UndefVarError`, not the defect the mutant
  names. Read the failed assertion's message, and spell the mutant so its only change is the
  defect (M5, *Simplify the optimiser package and the learning package for 0.9*)
- **[MG-60]** a mutant reproducer that reads any failure of the test run as a kill, and never runs the tests
  on the unmutated tree: a test file that fails there for another reason — a dependency that
  today's resolution breaks, a missing helper, two files that clash in one module — reads as
  "every mutant killed". Run the tests once without a mutant first, and give a failure there an
  exit status of its own (J8a round 1, *Strengthen the Julia coding layer of the harness*)
- **[MG-61]** a round-off tolerance given as a constant relative factor with no derivation (`1e-9·n`): it
  accepts a real fraction at the domain's own scale (a stride of 100) and a whole step at 10⁹.
  Derive the bound from the roundings of the computed value, and test one input inside the bound
  and one outside (P38b verify 2, *Rewrite the reduced basis packages*)
- **[MG-62]** a moved test that gains a `Float32` run while its "must fail" guard keeps an absolute
  threshold: `> 1e-3` lay below the `Float32` pass bound `100 eps(T)/Δt ≈ 0.012`, so the guard no
  longer proved the pass check non-vacuous. Give the guard the pass bound of the same `T` (C1,
  *Move the Hamiltonian and Lagrangian networks out of the learning package*)
- **[MG-63]** a call site of a renamed function outside the directories the spec's count reads: the count over
  `src/ test/ docs/ scripts/` missed `README.md`, which holds the same call, and a count over the
  same four directories on the head reads a pass while the README still calls the old name. Count a
  rename over the repository with a `*.jl`/`*.md` glob, and keep the changelog out by name (M6
  round 1, *Simplify the optimiser package and the learning package for 0.9*)
- **[MG-64]** a test that cannot fail for the property it names: the accuracy's new testset said the result
  carries the loader's element type, and every case paired the loader with a model of the same type,
  so the two readings of the fraction agreed on all of them and the mutant survived. Add the mixed
  pair — a model of the other element type on the loader — that separates them (M6 round 1b,
  *Simplify the optimiser package and the learning package for 0.9*)
- **[MG-65]** a count of a set that the prose states, such as "runs three testsets", where the change deletes a
  member: the sentence keeps its number and the page is wrong in a way no test reads. Grep the
  sentence's own phrase from the delta's check (M6 round 1a, *Simplify the optimiser package and
  the learning package for 0.9*)
- **[MG-66]** a decided bound whose evidence was measured in another metric: the clause said "2e-6 absolute"
  while the audit's gradient column is a relative difference, and one `Float32` ULP already exceeds
  2e-6 at a value of 32, so no correct implementation meets it on gradients that reach 1e5. Read
  the metric of the evidence the decision quotes, and state the bound in that metric before the
  build (*M7 verify 2, the arbitrator's ruling, Simplify the optimiser package and the learning
  package for 0.9*)
- **[MG-67]** a testset moved into an existing `for T in REAL_ELTYPES` loop of a file that seeds once: the
  moved calls now draw from the stream before the networks the file already built, and a
  seed-dependent comparison elsewhere in the file flips (`projection_error(rs1) <
  projection_error(rs2)` at one seed in twelve). Give the moved calls their own loop after the
  existing ones, and keep the draw order (*M7 verify 2, Simplify the optimiser package and the
  learning package for 0.9*)
- **[MG-68]** **a test helper that stands for a reference value and copies the number instead of taking the
  constant as an argument:** a fix moved `newton_tolerance` into `testsetup.jl` and wrote
  `8 * eps(T)`, the current value of the oracle's `f_abstol`, so the clause that says "read
  `SOLVER_OPTIONS.f_abstol`" was met by copy, and the number cannot follow the oracle. Give the
  helper the options tuple (`f(T, SOLVER_OPTIONS)`), let the calling test file include the oracle,
  and test the helper on a second options tuple whose value differs, so a helper that ignores its
  argument fails (D verify 3 and 4, the plan that revives the multisymplectic package)
- **[MG-69]** **a mutant that only an error bound over a window can kill, where a boundary effect inside that
  window masks the term:** dropping the `∂L/∂u` term moved the `SineGordon` solution by `1e-3`, and
  the free boundary's own error travelled inward at `1/√c` and swamped it, so the bound over
  `3:end-2` gave `5.21e-3` clean against `5.77e-3` mutated. Bound the interior the boundary error
  has not reached by the final time (`7:end-6`), and state why that window is outside the boundary's
  reach (`D`, the plan that revives the multisymplectic package)
- **[MG-70]** a manual page's bare `@ref` to a name the package does not export: Documenter resolves a bare
  target through the package's exports, so the reference fails while the same name's `@docs` entry
  renders, and the explicit target, which names the binding's module, resolves. Build the docs before
  and after the page's edit and compare the two error sets: a `Documentation` job that is already red
  on the base hides the class a page adds (C3, the Hamiltonian and Lagrangian networks' package)
- **[MG-71]** **a generated page that grows past Documenter's `size_threshold` while every test stays green:**
  one `@autodocs Modules = [P]` on `library.md` renders every docstring the package holds, so a part
  that adds a page of them pushed it to 224 KiB against the 200 KiB default — `main` passed and both
  of the part's heads failed with `HTMLSizeThresholdError`, which no critic read for three rounds,
  because a `Documentation` job is not a required check. Split the page by source layer, each
  `@autodocs` with its own `Pages` list, and leave `size_threshold` alone; a file dropped from every
  `Pages` list is the mutant, and a local `makedocs` catches it through `checkdocs = :all` and
  `warnonly = Symbol[]`. Read the docs workflow on a head that adds docstrings (F verify 3, the plan
  that revives the multisymplectic package)
- **[MG-72]** a testset label that states more than the testset shows: a label claimed that no monolithic
  expression builds a two-integrator chain, and one builds at width 2, while every assertion of the
  testset passed. Write the label from what the testset compares, and probe the claim the label
  makes (C3, the Hamiltonian and Lagrangian networks' package)
- **[MG-73]** a `KNOWN_ISSUES.md` entry that attributes a `core` file's budget overrun to the branch: the file's
  time follows the machine's load, so the entry needs a paired measurement of the same file on a tree
  of `origin/main` and on the branch, each run alone from a cold process. Without it the entry
  records the load, and the verifier can only call it unverified (C3, the Hamiltonian and Lagrangian
  networks' package)
- **[MG-74]** **a post-PASS fix committed on top of the release commit:** the tip is then no longer
  `Release <version>`, and a spec clause that reads the last commit — subject, `1 1` numstat in two
  files, a heading date equal to the commit date — fails on the head the pull request carries,
  although the release commit met it when it was pushed. `record_head.sh` showed it only when the
  dispatcher reran the gate on the new head. Put the fix beneath the release commit on
  `<branch>-recut`: keep the content commits, add the fix as one commit, and cherry-pick the release
  commit last, so its author date and the heading keep their day (P51 finish,
  *Rewrite the reduced basis packages*; now a plan-wide rule in that plan's §L)
- **[MG-75]** **a part's file list that excludes a page the branch makes false:** `docs/src/paper.md` counted
  "Four scripts in `scripts/`" and the branch added a fifth, and no clause saw it because the list
  owned `scripts/` alone. Read every page that counts, lists or tabulates what the diff adds, and
  put it in the part's files (P39, *Rewrite the reduced basis packages*)
- **[MG-76]** **a docstring `@extref` link where the docs define no `DocumenterInterLinks`:** Documenter 1.19's
  `XREF_REGEX` matches only `@ref`, so `[`f`](@extref)` falls through to the local-file path, and
  `makedocs` stops with `invalid local link/image: file does not exist` and `[:cross_references]`.
  A build that merely warns on the base fails here, because one unresolved link is an error. Write
  the name in plain backticks, or give `docs/make.jl` the plugin (P39 round 1,
  *Rewrite the reduced basis packages*)
- **[MG-77]** **a Markdown file under `docs/src/` that a page reads in and that no `pages` entry names:**
  Documenter builds every `.md` below `docs/src/` as a page of its own unless `makedocs` sets
  `pagesonly = true`, so a table that a page includes with `Markdown.parse` from `docs/src/assets/`
  also appears as `assets/<name>.html`, or as `assets/<name>/index.html` with `prettyurls`,
  reachable by its URL and from no menu, and the build passes. Write such a fragment outside
  `docs/src/`, or give it another extension, and list `docs/build/` after a local build for an
  `.html` that no `pages` entry names (I3b round 1, the plan that revives the multisymplectic
  package)
- **[MG-78]** **a text fix that generalises from the one instance it verified to its neighbours:** the sentence
  said `--seed` names the run "like every other option here", and of the four neighbours it named
  only the seed did. Read the source of every claim a generalising phrase covers — `run_id(o)` named
  six options and none of those four — and write the list out instead of "every other" (P39 verify 3,
  *Rewrite the reduced basis packages*)
- **[MG-79]** **a clause met through a term outside the quantity the clause names:** the clause asked that
  reconstruction plus a cross-modal loss fall to half its value after initialisation, and the script
  asserted on its own training loss, which held a third term. Only the third term fell; the clause's
  sum stayed at 1.0001, because the initialisation already put it at its optimum. Assert on the
  clause's quantity, recomputed from the library's functions, and train on more only beside it
  (H round 1, *Implement multi-modal symplectic autoencoders*)
- **[MG-80]** **a named mutant whose test the correct code fails as well:** the test asserted that a mutant
  term fails a reduction assertion, and the correct term failed the same assertion in the same
  setting, so the test passed whichever term the code held. Add the contrast: the correct code
  passes the assertion where the mutant fails it. A mutant whose term is zero to round-off makes the
  assertion compare two round-off values; give it a term above round-off beside it (H round 1,
  *Implement multi-modal symplectic autoencoders*)
- **[MG-81]** **a written output series whose test checks only its length or type:** a run file held the field
  energy, two drift series and a count every step, and the tests read their lengths. Mutants that
  wrote zeros, or another series in place of one, survived. Recompute each written series at a few
  steps from the stored state, by an independent route, and compare values; pick a case where the
  series is not zero (I1 round 1, *Implement multi-modal symplectic autoencoders*)
- **[MG-82]** **an in-place function whose tests read only its return value:** `f!(out, args...)` writes `out`
  and returns it, and every test compared the returned array with the expected one. Mutants that
  return a correct fresh array and leave `out` wrong, or never write it, survived. Assert
  `f!(out, args...) === out` and compare `out` itself, with `out` prefilled with values the correct
  result does not hold (L3 round 1, *a dynamical low-rank plan*)
- **[MG-83]** **an allocation bound set far above what the call allocates:** the bound
  `32(nx + nv) r · sizeof(T) + 16384` lay two to three orders of magnitude above the measured
  bytes, so a temporary `nx × r` array that the clause forbids passed it. Count the arrays the call
  allocates, add a fixed allowance for their headers, and check that one more array of the
  forbidden size breaks the bound at every tested size; take the minimum of a few calls (L3 review,
  *a dynamical low-rank plan*)
- **[MG-84]** **a constant factor of a formula tested only where it equals 1:** the one test of
  $|E_1| = k\,(2/N_x)\,|\cdot|$ used $k = 1$, and every other check was a log slope, which a constant
  factor does not change, so dropping $k$ survived. Give the fixture a value of each factor other
  than 1, with the expected value worked by hand (I1 round 1, *Implement multi-modal symplectic
  autoencoders*)
- **[MG-85]** **a feature summary outside the part's files that the new feature makes stale:** a part added
  theory pages and diagnostics, and its *Files* named only the docs and the source; the README's
  section on the same area still described the package before the part. Search the README and the
  docs index for the summary of the area that the part extends, and add each hit to the part's
  *Files* or to a named follow-up (F, after the merge, *a Runge–Kutta diagnostics plan*)
- **[MG-86]** **a quoted number checked against its committed table by a search of the whole page:** a test
  that asserts each quoted value occurs somewhere on its page passes when the value moves to
  another row, or when a row's own cell changes while the same digits stand elsewhere on the page,
  and four mutants of that kind survived. Bind each entry to its row or its sentence: find the row
  by its label, then assert the cell, and assert that each row holds exactly its entries (L2 round
  1, *a remapping benchmark plan*)
- **[MG-87]** **a cell of a results table that the list of checked entries does not name:** a test that
  iterates over the listed entries cannot see a cell that has no entry, and ten cells of one page
  had none. Add a completeness test that walks every number row of each page and requires an
  entry, a range entry or a whole-row class test for each cell (L2 round 1, *a remapping benchmark
  plan*)
- **[MG-88]** **a docstring in a test helper after `import SymPyPythonCall`:** the docstring of one helper
  function cost 48 s of load in each test file that includes the helper (a docstring on another
  function 0.1 s, no docstring 0.0 s), so a file looked as if it needed a split to meet a 60 s
  limit. Measure the load of each `include` before a split, and write the documentation of such a
  helper as a `#` comment (P, the build's stale premise, *a Runge–Kutta diagnostics plan*)
- **[MG-89]** **a branch verifier that rewrites decided wording:** at the finish, the verifier "corrected" a
  phrase that the spec decides verbatim, and a *Done when* clause greps for that phrase, so the
  clause failed; a restore commit and a second verifier pass followed. Pass the decided phrases to
  the verifier as fixed text, and run the clause's grep again after the verifier (NI2d finish,
  *Port the solver consumers to the solver package*)
- **[MG-90]** **a docstring or comment edit that changes a file's line count:** every `file:line` that
  a document cites below the edit moves, also in a `KNOWN_ISSUES.md` entry that does not yet cite
  an anchor, as the known-issues rule asks. A one-line growth of a
  docstring made four citations of one file stale, and a later rewrap moved them again. After the
  last edit to a cited file, print each cited line with `sed -n '<line>p' <file>` and compare it
  with the entry's claim (NI2c, *Port the solver consumers to the solver package*)
- **[MG-91]** **a formal statement that is an instance of its source's statement in another setting:** a
  claim anchored a Jacobi failure on a phase space to a theorem that shows the same construction
  failing on `gl(3)`, and the critic read it as a parallel example, not a part of the anchored
  statement. Decide in the spec, for each such claim, whether the instance states its anchor, and
  name the part of the source that stays unformalised (K, *a plan that registers the claims of
  formal project notes*)
- **[MG-92]** **an allocation check on macOS whose array exceeds `libmalloc`'s 2 MiB large-block cache
  threshold (`2^21` B):** `libmalloc` on macOS arm64 reuses freed large blocks up to 2× larger for
  allocations above 2 MiB, inflating `@allocated` even under a minimum of five warm readings
  (`512 × 512 Float64` at `2 101 248` B and `1024 × 1024 Float32` at `4 194 368` B flaked under GC
  churn while staying flat at `256 × 256`). Keep the measured array at or below 2 MiB and
  stress-test the check under GC churn and larger prior frees (P2 round 1a, *Make the allocation
  checks robust*)
- **[MG-93]** **a unit test of a minimum-of-`n` allocation helper that spikes only on the first or interior
  reading, or passes no keyword arguments:** a mutant that keeps only the last reading
  (`bytes = @allocated ...`) or drops `; kw...` passes every assertion. Spike on the final reading
  (`n + 1`) as well as an interior reading, and pass required keyword arguments whose values
  control the allocation (P1 and P2 round 1a, *Make the allocation checks robust*)
- **[MG-94]** **a positive allocation control that relies on compiler-elidable `SubArray` view allocations:** a
  comparison kernel whose only allocations on Julia 1.12 and 1.13 are `@views` column views
  allocates `0` B on Julia 1.14-rc1 and nightly once escape analysis eliminates the views, turning
  the `> 0` control red on newer Julia versions. Use a positive control whose heap allocation
  escapes into a caller-visible reference so no compiler pass can elide it (P1 CI `Julia pre`, the
  optimiser package, *Make the allocation checks robust*)
- **[MG-95]** **a stateful solver or integrator measured across repeated warm calls without resetting its
  iterate:** running `solve!` or `steps!` six times on the same state converges on the warm-up call
  and runs calls 2–6 from the converged iterate with zero work, or drifts into a failed iterate
  that exits early at `0` B. Reset the mutable state before every measured reading, verify non-zero
  work or state movement, and check that every measured call succeeds (P3 and P22 round 1, the
  solver package and the integrator package, *Make the allocation checks robust*)
- **[MG-96]** **an allocation-introducing mutant or probe whose allocated array never escapes:**
  `length(Vector{Float64}(undef, 16))` and an unused `Base.inferencebarrier(Vector{Float64}(...))`
  elide or dead-code-eliminate to `0` B on Julia 1.13, causing positive controls to fail or mutants
  to survive as equivalent. Escape the array into a caller-visible `Ref(Float64[])` in test probes,
  and wrap mutant allocations in `Base.donotdelete(...)` (P17 round 1 and P18–P25, *Make the
  allocation checks robust*)
- **[MG-97]** **a unit test of a minimum-of-`n` allocation helper that checks only a spike on the final reading
  (`n + 1`) and never makes call `n + 1` the sole clean reading:** a mutant that measures only the
  first warm call (running calls `3:(n + 1)` unmeasured) or drops the final call `n + 1` from `min`
  passes a spike-on-last check. Add a spike on the first measured call (`2`) and a case that
  allocates on every measured call except `n + 1`, for both default `n = 5` and an explicit `n > 1`
  (P17 review, *Make the allocation checks robust*)
- **[MG-98]** **a test-suite migration whose census predates concurrent merges on `origin/main`:** test files
  merged on `main` after the census keep local `@allocated` helpers and make file counts stale.
  Merge `origin/main`, re-grep `test/` for `@allocated` and `@allocations`, and re-derive every
  file and assertion count against the merged tree (P5 and P6 round 1, *Make the allocation checks
  robust*)
- **[MG-99]** **one rule on a process that several passages state:** a fix of one passage leaves the others with
  the old condition, and each round finds the next one. Before the text, write the table of every
  event against every state, with one outcome per cell; let one passage own the rule, and let the
  others point to it (B round 1 and verify 2, *Find defects before the pull request opens*)
- **[MG-100]** **a phrase check of a rule text whose phrase leaves out the condition or the verb:** an exchange
  of two routes, or a reversed verb, keeps the phrase and passes. Take the phrase from the condition
  to the outcome (B round 1 and verify 3, *Find defects before the pull request opens*)
- **[MG-101]** **a raised floor of a test dependency that needs a newer release of a direct dependency of the
  package:** `test/Project.toml` requires a release of a problem package that needs version 0.21.11
  of an equations package, while the root `Project.toml` still allows 0.21.9. The ordinary
  suite resolves to the newest versions and passes; only the Downgrade job, which resolves both
  projects to their floors together, fails. Read the `[compat]` of the new floor and compare each
  shared dependency with the root's floor, before the push (O1d, a package of nonlinear integrators)
