# A numerical method — evidence

Full mechanisms, remedies, and attributions for `numerical-method.md`. Search by ID (`[NM-NN]`).

- **[NM-01]** `NaN` and `Inf` in an input, and at a trial point; a slope of `-Inf` read as descent
- **[NM-02]** **a non-finite input divided by a coefficient that the Jacobian's automatic differentiation
  carries as a dual number with zero partials:** the quotient rule computes `NaN · 0 = NaN` in
  every partial, so the whole row of the Jacobian is `NaN` and the LU throws (`SingularException`
  from the simple solver package, `ArgumentError` from `LinearAlgebra.lu`), where the residual
  alone would leave the step unconverged and recorded. A box scheme divided a forcing term by its
  cache's `λ::ST`. Divide by the plain value (`ForwardDiff.value`), and run a `NaN` and an `Inf`
  input through the whole solve, not through the residual (I2 round 1, *Revive the multisymplectic
  package*)
- **[NM-03]** a subnormal input; a result that underflows to zero; an anchor value near `floatmin`
- **[NM-04]** a scale of `1e±8`, and a scale that is **not a power of 2** — a power of 2 is exact and hides
  round-off
- **[NM-05]** the other precision: `Float32` and `Float64`; `Float16` where a type parameter admits it
- **[NM-06]** a mutant that no test can kill in one of the two precisions, because the only value of the other
  type that the test passes there converts exactly — a seed `c = Δ` in `Float64` whose only off-type
  value is `1.0f0`. Name the mutant as caught in the precision that kills it, and say why the other
  cannot (M1b verify 3, *Simplify the optimiser package and the learning package for 0.9*)
- **[NM-07]** **a precision wider than `Float64` that the base accepts, on a path that the part moves to a
  dependency's routine that only LAPACK types reach:** a local copy that decomposed in `Float64`
  and converted to `T` built a `BigFloat` model; the dependency's operator calls `eigen` in `T`
  and raises a `MethodError`. A spec that decides `Float32` and `Float16` leaves it open, and a
  parallel part's merged test can be the first to name it. List every element type the base
  accepts, wider ones included, and decide each (S3 after the finish, an MHD package's audit plan)
- **[NM-08]** a first trial step of `Inf`, or above the caller's ceiling; an invalid ceiling
- **[NM-09]** an empty, a one-element or a zero-width case; the edge of a grid
- **[NM-10]** **a reversed interval or domain (`lo > hi`) that the base type already accepts:** its steps are
  negative, so a weight such as `√h` throws a `DomainError` and a moment changes sign. Decide in
  the spec whether the part guards it or records it as a known issue of the base type. When
  several parts read the same type, say so plan-wide (L1 round 1a, *a dynamical low-rank plan*)
- **[NM-11]** a value read out of a live cache and stored beside the solution: it aliases the cache, so every
  stored entry ends up equal to the last one. Copy it, and give the test's fixture a
  step-dependent value so the test can see the difference (C, a package revival)
- **[NM-12]** **a function that reads tables a cache built from one object, and takes another object of the
  same size as an argument:** it gives a wrong result with no error. A `compute_L!` read the
  gradient tabulations stored in its cache and the weights of its distribution argument, so a
  distribution on another quadrature gave a relative difference of 0.306 and 0.5625, where the
  base gave 0.0. Guard on the identity of what the tables depend on, here the quadrature, with an
  `ArgumentError`, and test an argument of the same size built from another object (A5, *Rewrite
  the reduced basis packages*)
- **[NM-13]** a tie that round-off decides, for example a safeguard of the form `w <= wprev / 2`
- **[NM-14]** a square or a product of unscaled quantities, which overflows at extreme scales
- **[NM-15]** **a relative test `abs(r) <= rtol * bound` whose residual and bound grow from the same
  products:** both overflow to `Inf` together, and `Inf <= Inf` passes the test. A tree condition
  of an order check held for every order-2 tree of a tableau with `floatmax` coefficients, so the
  computed order was 2, and a tableau with `1e200` entries gave order 3 in `Float64` where
  `BigFloat` gave its true order 2. Decide whether a non-finite residual or bound fails the
  condition, and run an overflowing input (B rounds 1a and 1b, *the order diagnostics of a tableau
  package*)
- **[NM-16]** **a loss reported as a share of a sum that overflows:** where the sum over all terms is `Inf`, a
  finite part of it divided by it is 0, so a report of what a cut drops says "nothing" and its
  warning stays silent. Decide what a non-finite sum reports, and run an input whose single terms
  are finite and whose sum is not (M5c round 1, *the bracket-based methods of a Vlasov solver
  package*)
- **[NM-17]** **a field reset at the start of a step whose rollback begins later:** a splitting step cleared a
  diagnostic of its state and ran the first substep before its `try`, so a throw there left 0 in
  place of the old value. Another substep stood after the `try` and lost the factors too. Throw at
  every evaluation of the step, not only at one, and compare every field of the state (M2b round
  1b, the same plan)
- **[NM-18]** one scale formed as a scalar and applied to the whole gradient: `1/(‖R‖‖Y‖)` is subnormal in
  `Float32` once its product passes `1/floatmin(Float32)` and is zero at an extreme `Y` scale, where
  dividing each gradient entry by the two norms on its own leaves every entry finite. Divide per
  entry, and measure the scalar's own threshold before a comment claims it holds (M1b round 1b,
  *Simplify the optimiser package and the learning package for 0.9*)
- **[NM-19]** **a truncation relative to the largest singular value of a matrix whose rows carry different
  units:** `pinv(S; rtol = 1e-10)` on a Schur matrix whose rows of the zeroth and the second moment
  differ by the scale of `v²` dropped every direction once the velocities were scaled by 100, so
  the remap stopped at `τ = 0` where the base reached `τ = 0.661`. Equilibrate before the
  truncation, and test the step with one row and its right side scaled by a factor that is not a
  power of 2, at both ends of `1e±8` (M2 round 1a, *a particle remapping plan*)
- **[NM-20]** **an equilibration scale read from a matrix that may be indefinite, or from a companion that
  overflows first:** `sqrt.(diag(S))` throws a `DomainError` where one curvature is negative
  (weights of both signs), and the diagonal of the semidefinite `G |H|⁻¹ Gᵀ` overflows to `Inf`
  while `S` is finite, so `S ./ (d * d')` is 0 and the step is a silent zero. Take the scale as
  the norms of the factor `|H|^{-1/2} Gᵀ`, which `norm` keeps finite, and run a signed input and
  one whose single terms are near `floatmax / 2` (M2 verify 2 and verify 3, the same plan)
- **[NM-21]** **a row of a `SparseMatrixCSC` read through a generic view, `norm(view(W, i, :))`:** each row
  searches every column, so the scale line costs `O(rows · N)` and took 0.117 s of a 0.126 s step
  at `N_g = 64` and `N = 1e5`, where the base's dense solve took 0.0054 s. Read the columns of the
  transpose, and time the line at two sizes before a PASS: the branch verifier found it after the
  critics (M2 finish, the same plan)
- **[NM-22]** a counter or a budget that a relative stop cannot end, such as a bracket whose lower end is 0
- **[NM-23]** **a test of a guard's inclusive bound that runs a real solve at that bound:** a check that
  `maxit = typemax(Int32)` passes the guard ran a Gauss–Newton solve with that budget, which never
  fails fast under a regression that stops convergence; under one mutant it ran for 26 minutes.
  Test the bound with a call that the guard, or an error raised before any evaluation, ends, and
  give every solve the budget its scenario names (A, *a remap-fit plan*)
- **[NM-24]** an aggregate whose value depends on data the case set does not name: an accuracy whose error count
  is floored rather than halved agrees with the halved form on every fully labelled case, and moves
  its value on a sample that carries no label. Name that input in the decided edge, and keep the
  arithmetic the base used (M6 fix 1, *Simplify the optimiser package and the learning package for
  0.9*)
- **[NM-25]** a status that hides a failure, such as *stalled* for a large increase
- **[NM-26]** **a return that substitutes an earlier iterate for the one the last step reached, with that
  iterate's whole status:** a least-squares solve of the solver package kept a stationary step
  start `x_k` when the step left it, and returned `x_k`'s status, so it dropped the solve-wide
  counters that the discarded step added — the `step_failures` of a failed line search with a
  decreased merit, and the `promoted` flag — where the `SolverStatus` docstring says
  `step_failures` counts every step-rule failure of the solve. Three critic rounds missed it; the
  branch verifier found it after the PASS. Take the fields that describe the iterate (the
  iterations, the residual norm, the step norm, the diagnostics) from the iterate returned, and the
  solve-wide counters from the status after the discarded step, and test each counter on that
  return (S, *a remap-fit plan*)
- **[NM-27]** a finite-difference reference whose error the check divides by a quantity that can approach zero
  across draws: no fixed-step `Float64` difference meets a relative bound on every draw there, and
  the reference must be taken in `BigFloat` at a small step. Measure the reference's own error over
  the seeds before a tolerance is claimed (E verify 2, *Extend the Lagrangian network package with
  the methods of the literature*)
- **[NM-28]** a reference solved by the same method from the same start as one of the variants it measures:
  the variant runs through the reference's iterates, and where the step that meets the variant's
  tolerance also meets the reference's, both stop at one iterate and that row's error is exactly
  `0.0`, an identity that a table reads as agreement. Measure the row at a second size, where the
  reference takes more steps, before the table or a comment states it, and write the note beside
  the table (BB, *Design the solver package*: `0.0` at `n = 256`, `6.3e-11` at `n = 64`)
- **[NM-29]** a scale by the largest absolute entry, tested only on vectors whose largest entry is positive:
  `maximum(u)` in place of `maximum(abs, u)` survives, because it drops every point whose largest
  entry is 0 and whose other entry is negative. Add that point to the case set (E verify 3, the
  same plan)
- **[NM-30]** a minimiser near an end of the bracket, where a safeguard on the interpolated step falls back to
  bisection (K13, round 5 of the loop benchmark)
- **[NM-31]** a bracket a few ulps wide, where the interpolated or bisected step rounds to a step already
  tried: the search evaluates one step twice, in 2 of 20 000 random `Float32` lines and in none in
  `Float64`; one of them took 21 trials at 20 distinct steps. Decide whether a repeated step ends
  the search, and probe merits that oscillate below their round-off (C round 1b, *Redesign the
  optimiser package*)
- **[NM-32]** a near-quadratic merit, where the cubic coefficient of an interpolation is round-off and the root
  formula cancels (K7, round 5)
- **[NM-33]** a merit equal to `φ(0)` at two trials, and a merit that is not monotone, with `φ(α) = φ(0)` at a
  large step and a decrease at a smaller one: a stop on equal merits returns *stalled* where a
  decrease exists (K10, round 5; the C1 replay of l14)
- **[NM-34]** a stationary point that is a maximum, which a test of the slope's sign accepts; a test on a convex
  merit only does not show it (K12, round 5)
- **[NM-35]** a bit-for-bit comparison of a floating-point expression across two compilation contexts,
  architectures or Julia versions: the compiler may contract `muladd` or reorder a reduction in one
  context and not the other, so the result differs by a few ULPs when every operand is bit-identical
  (L-a verify 2 and 3, L-b verify 2 and 3, *Design the solver package*). Differences of one or a few
  ULPs (at least up to `8 ulp`, `8 * eps(real(T))`) are acceptable and never block. Write every
  operand out of a kernel whole and compare those exactly, and compare the result at an ULP bound of
  at least `8 * eps(real(T))` — a wide tolerance on the result alone hides a corruption of an
  operand that reaches only it.
- **[NM-36]** a solver swap that changes the quantity a tolerance bounds: the old solver tested `maximum(abs, F)`
  where the replacement tests `‖F‖₂`, so the same `abstol` is now stricter and rejects a solve the
  reference accepted (P44, *Rewrite the reduced basis packages*)
- **[NM-37]** an exception raised by the model inside the solve, which reaches the caller instead of the solver's
  own residual-and-iteration error, so the solve's failure contract does not cover it (P44, *Rewrite
  the reduced basis packages*)
- **[NM-38]** a complex element type where a norm feeds `maximum` (no `isless` on `Complex`), or where a buffer
  of the element type adds in another order than the real reduction it replaces, so a halving count
  shifts at a threshold (G8, the verifier after verify 3, and verify 4)
- **[NM-39]** a singular input to an in-place LAPACK call that ignores `info`, where the `\` it replaces raises
  `SingularException` (G8, the verifier after verify 6)
- **[NM-40]** a value check weakened from `==` to `rtol`, which leaves alive a mutant of an input such as the
  norm; keep a direct check of that quantity (G8, verify 5)
- **[NM-41]** a `Float32` precision row whose fixture builds its scale as a `Float64` literal: the input is
  promoted, so the row measures the other precision, and every figure taken from it describes the
  promoted path — the check 3 ratios quoted in a CHANGELOG named a `Float64` input under a
  `Float32` heading. Convert the scale to `T` and assert `eltype(C) === T` in each input set
  (M4, *Simplify the optimiser package and the learning package for 0.9*)
- **[NM-42]** an untimed warm-up of a device measurement that is not synchronized, so the device's unfinished
  work lands in the first timed sample: synchronize the warm-up exactly as every timed call is
  (M4, *Simplify the optimiser package and the learning package for 0.9*)
- **[NM-43]** a docstring that states a kernel's guarantee without the domain its rows cover, such as the
  sizes and the scales: it reads as universal, while elimination overflows outside them. Name the
  tested sizes and scales in the contract, and where it fails (M4, *Simplify the optimiser
  package and the learning package for 0.9*)
- **[NM-44]** a docstring signature rewritten when the type alias it named goes away: the new spelling can be
  wider than the methods it documents, as `DataLoader(data::NamedTuple{(:q, :p)})` was for methods
  that require one array type. Compare each rewritten docstring signature with the `methods` it
  heads (B1, *Move the Hamiltonian and Lagrangian networks out of the learning package*)
- **[NM-45]** a bit-for-bit pin recorded from the parent commit whose value passes through a LAPACK
  factorisation of a seeded draw, such as the QR of a `StiefelManifold` initialisation: OpenBLAS
  0.3.29 (Julia 1.12.7) and 0.3.30 (1.13.2) give the same `randn` and different last bits of the
  orthonormalised weight, so the pin holds on the Julia that recorded it and reddens the floor
  suite. Record such a pin on both versions, and set the leaf to a fixed, exactly orthonormal
  matrix before the pinned pass (M5, *Simplify the optimiser package and the learning package for
  0.9*)
- **[NM-46]** **a reference table of solver outcomes recorded on one machine and compared exactly on
  another:** OpenBLAS picks its kernels by CPU, so a factor differs in its last bits between an
  Apple ARM and an x86 runner, and between two x86 runners. A cell on a knife edge turns those bits
  into another return code, or an iteration count off by up to 100: a stopping test or a
  line-search acceptance decided on a few ulps, or a full-step orbit that is chaotic. A few-ulp
  tolerance on the outcome cannot help. Rerun each cell with its start, its residual and its step
  moved by a few ulps on the recording machine, mark the cells that move, compare only the others
  exactly, and read the first CI run on every runner before the critic (AT round 1, *Design the
  solver package*: 42 of 1206 cells on the x86 runners, 40 of them moved by a 1–4-ulp
  perturbation against 3 of 100 controls)
- **[NM-47]** **a test cap on a measuring tool's own floor, set from the largest value that one machine
  recorded:** the floor of a finite-difference oracle at an ill-posed fit scattered ×16 across the
  CI matrix on the base (4.29e4 to 7.06e5 in units of `eps · scale`), and the cap sat at 1.4 × the
  macOS value. A port that moved the fit by counting steps in place of trials gave 1.07e6 on one
  x86 runner and 6.2e5 on another, after both critics and the local suite passed. Before the
  critic, read the cap's quantity from the `@info` records of every job of the base's last CI run,
  and set or keep a cap only with a stated margin over that spread (MSI1 round 1, *Port the solver
  consumers to the solver package*)
- **[NM-48]** **a control of a seeded problem generator asserted over the whole generated set, when the set
  also holds fixed entries:** an assertion that a drawn quantity varies, such as a degree, a cell
  count or a quadrature count per direction, passes when the draw loses a value that the fixed
  entries supply, and a mutant that pins the draw survives. Two fix rounds closed the critic's
  reproducers one at a time. Split the set into its drawn and fixed entries, assert each drawn
  control as an equality with its full range over the drawn entries in each direction, and assert
  the fixed entries exactly (R0, *Revive the multisymplectic integrator package*)
- **[NM-49]** a test of a decided threshold brackets it with one case on each side within about 25 %, and the
  builder runs the mutants at half and at double the threshold (part G, *Implement multi-modal
  symplectic autoencoders*)
- **[NM-50]** **a penalty built on a determinant of a matrix that can be singular:** ChainRules' `det` rule
  computes `inv(A)`, so the parameter gradient throws `SingularException` at the very point the
  penalty pushes away from, while the value there is finite. Give the determinant a cofactor
  pullback, assert a finite gradient at the singular point, and test the cofactor's sign,
  orientation and seed on a non-symmetric matrix (C round 1, *Extend the Lagrangian network package
  with the methods of the literature*)
- **[NM-51]** **a new default that reads a higher derivative of the network:** it reaches an overflow that the
  old default never did, and tests of other parts that pass on their fixed seed become
  seed-dependent; a `softplus` Hessian in `Float32` was not finite on 28–64 of 200 seeds per call
  shape. Sweep each call shape over many seeds at the test's own sizes, and assert a finite gradient
  beside any `!all(iszero, …)`, which a `NaN` passes (C verify 4, same task)
- **[NM-52]** **a clause that asks a difference of two nearly equal numbers to keep its relative accuracy:**
  `softplus(x) − x` against `exp(−x)` at `x ∈ (20, 30)` cannot be met, because the correctly rounded
  `softplus(20f0)` is exactly `20f0` and the `Float64` sum rounds the low bits away — no
  implementation fails it, so the critic fails the *part* instead. State the accuracy of the value
  itself against a `BigFloat` reference, and keep the far end of the domain in the tuple (A2 round 1,
  *Extend the Lagrangian network package with the methods of the literature*)
- **[NM-53]** **a ruling that changes the design, applied without re-running the named mutants:** the kill map
  of a spec is a measurement, and a new form changes which test the mutant fails in or whether it
  fails at all; registering `softplus` as a symbolic primitive left MU1 alive in the sweep whose
  `catches:` named it. Re-run every named mutant against its named check before the next round, as
  for a written spec, and amend each `catches:` line the ruling touched (A2 verify 2, same task)
- **[NM-54]** **a recording fake that stores one property of its arguments:** a recorder that stored `eltype`
  could not see that its caller passed `n × 1` matrices where the contract names column vectors, so
  the mutant that did so survived the whole file. Record the property the clause constrains
  (`ndims`, a size, an order) beside the type, and assert the count of calls (D verify 3, *Extend the
  Lagrangian network package with the methods of the literature*)
- **[NM-55]** **a test deleted because a defect called it a tautology, on a claim nobody exercised:** a critic
  said `fieldtype(typeof(ansatz), :u) === typeof(ansatz.u)` "can never fail for any struct", a brief
  passed the claim on under a "verified by the dispatcher" header, and the builder deleted it. With
  the field declared `u::U` the two sides agree; with `u::Function` they do not, so the deleted pair
  was the only check that caught a mutant of the declaration, and the loop left beside it —
  `isconcretetype(typeof(f))` — was the tautology. Run the mutant of `src/` the test is meant to
  catch, cold, before a brief orders a deletion, and keep the test unless that mutant SURVIVES with
  it in place (G verify 2, *Revive the multisymplectic package*)
- **[NM-56]** **a trace basis whose boundary condition silently shrinks the space its coupling's corner rule
  assumes:** a network ansatz built its trace basis with `Dirichlet()` while the multiplier coupling
  drops the first and last space function as corner functions — a rule written for `Free()`. On the
  Dirichlet basis it dropped two interior functions instead, so the bottom multipliers spanned 4 of
  the 6 dimensions at `degree = 3`, `ncells = (2, 5)` and **none** at `degree = 2`, `ncells = (3, 2)`,
  and no test noticed: the count was pinned against a basis of the same kind. Build the basis the
  coupling's own rule assumes, and pin the multiplier count against a basis of a stated boundary
  condition rather than against "the same degree and cells" (F, review of PR #44, *Revive the
  multisymplectic package*)
- **[NM-57]** **a device test whose pinned vendor status differs on the local stack:** `test/devices/metal_vendor.jl`
  asserts `F_neg.info == -2` and this machine's Metal 4.1 / macOS 27.2 returned `3`, on the branch and
  on a `git archive` of the base alike, while CI's `Metal` job passed at both heads. A device
  assertion that fails in the full suite is measured on an exported base tree and against the head's
  `Metal` job before it is called the part's; the round's record names it (AX and BA round 1, the
  solver package)
- **[NM-58]** **a cell of a comparison table labelled from the plan and not from the call it records:** a
  benchmark that writes each cell's method from the pairing table keeps a correct label when an
  adapter passes another solver, another line search or another linear solver, so every verdict
  reads as consistent and a wrong pairing never shows. Build the label from the objects that the
  adapter passes to the call, and give each adapter a mutant that swaps one of them (Y1 round 1,
  *Design the solver package*)
- **[NM-59]** **a verification test that reads a hypothesis at a point, or trusts a user-supplied derivative on
  the box:** an interval Newton test decorated `F` at the box centre and `J` on the box and never
  `F` on the box, so with the automatic-differentiation Jacobian a discontinuous `F`
  (`x + floor(x) + 1/2` at `0`) certified a box with no root; with an analytic `J` that is not the
  Jacobian of `F` a false certificate is possible by construction. Read every hypothesis of the
  theorem from `F` on the whole box, and never read the user's derivative; add a discontinuous `F`
  and a neighbour search (`round`, `mod`, `trunc`, `ceil`, `sign`, `hypot`, `max`, `min`) to the
  round's probes (VC verify 2, the solver package)
- **[NM-60]** **a literal element-type tuple that the repository's own matrix check refuses:** a fix wrote a
  literal tuple of element types in a test loop header, and `test/quality/matrix.jl` flagged it.
  The fix builder and the critic ran only the part's test file, so only the full suite saw it: the
  round ended with a critic PASS and a failed suite. Loop over the shared element-type constants,
  filtered where a type does not apply, and run the repository's quality files with the part's
  test file in every round that edits a test header (CH verify 2, the solver package)
- **[NM-61]** **a check of the whole of `src/` placed in the mirror file of one source file:** a source scan
  in `test/<path>.jl` runs under `run-tests.jl … affected` only when a file of `src/<path>`'s
  directory changes, so a change elsewhere in `src/` that breaks the scan passes every affected
  run. Put a whole-source check under `test/quality/`, which `affected` adds on any `.jl` change
  (part G, a package audit plan)
- **[NM-62]** **a mutant of a quality check run with `mutate.jl --warm`:** the warm mode leaves every file
  under `test/quality/` out of its coverage runs and its warm runs; only a cold run runs it. A
  mutant whose lines the coverage lists and no other unit runs is NO-COVERAGE and never runs, so
  the quality check that catches it never sees it. Run a quality check's mutants with `--list`
  (part G, a package audit plan)
- **[NM-63]** **a host-factor routing that moves the last bits of a solve, checked against the part's own test
  files and the regenerated reference only:** other parts' tests pin outcomes that read the same
  factor — an iteration bound (AF Check 6: RASPEN `<= 6` gave 7) and a set of cells that return
  SUCCESS (AU Check 1b: the regenerated reference dropped a cell from it) — and only the full suite
  runs them. Two rounds failed on them after the kernel had no defect left. Regenerate the
  reference first, run the full suite on that head in the same round, and search the tests for
  counts and cell sets that read the changed solver's outcomes before the critic (RL round 1 and
  verify 2, the solver package)
- **[NM-64]** **a widened exponent that a reader outside the part takes as one power of two:** a fix let a
  factor's scale exponent go below `-emax` for a subnormal matrix, and an elimination helper
  outside the part's scope built `ldexp(one(R), -e)` from it, which is `Inf`, so the solve returned
  NaN where the base was finite. The critics judged the files of the part and passed it; only the
  verifier's read of the field's other readers found it, after the PASS. Before round 1, list every
  reader of a field or a return value whose range the part widens, and probe each one at the new
  ends of the range (SN finish, the solver package)
- **[NM-65]** **a homotopy or a blended residual whose two terms scale differently:** the fixed-point form
  `λ F(x) + (1 − λ)(x − x₀)` mixes a term that scales with `F` and one that does not, so `F → s F`
  moves the path, and at `s = 4√floatmax` its corrector stalled. A normalisation by
  `σ = ‖F(x₀)‖∞` made it invariant under `F → s F` but not near a root, where `σ` goes to zero and
  every start a few ulps from the root stalled; `σ = max|J(x₀)|` passed both. At a subnormal scale
  `s` the homotopy still missed a root that the plain Newton solve reached. Decide the
  normalisation in the spec against the scale row, a subnormal scale and a start within a few ulps
  of the root, and test all three (CO round 1, verify 2 and verify 3, the solver package)
- **[NM-66]** **a start at a fold of the path's parameter:** a continuation from `x₀` where `H_x(x₀, 0)` is
  singular has a singular bordered system along `e_λ`, so "λ increasing" picks no orientation; the
  cubic `x³ − 3x − 5/2` from `x₀ = 1` returned `STALLED` with no step, a case that no clause
  decided, and the verifier found it after the PASS. Decide in the spec what a start at a fold
  returns, and test a start exactly at one (CO finish, the solver package)
- **[NM-67]** **a member solver whose default stop is relative to the first residual alone, run from a start
  already at round-off:** with `f_abstol = 0` and `f_reltol = √eps`, `Newton()` returned
  `STALLED` from all 289 starts within 8 ulps of a linear root, because `‖F(x₀)‖` is itself
  round-off and no step reduces it by `√eps`; a composite method that runs it as its last
  corrector inherits the stall. Test the member and the composite from a start within a few ulps
  of the root (CO verify 2, the solver package)
- **[NM-68]** **a solve whose relative stop is measured against a start residual that the state's scale
  inflates:** an implicit-midpoint substep set `f_reltol = tol` beside `f_abstol = tol ‖y₀‖`, and
  started from an explicit-Euler predictor. With the state scaled by `1e8`, the predictor's
  residual reached about `5e17 ‖y₀‖`, so the solve returned `SUCCESS` at `‖R‖/‖y₀‖ = 19.5`. The
  step raised no error and moved the `L²` norm by a factor of about `5e12`, while `3e8` threw as
  decided. Decide in the spec which stop a `SUCCESS` must meet, and test a scale between the
  decided extremes where only the relative stop is met (S1c2 round 1b, the solver package)
- **[NM-69]** **a record that one step writes for the next step, read by no test:** a refactor moved the
  writes of the forcing record into a helper. The next Newton step's Eisenstat–Walker term reads
  that record: the step count, the previous residual norm and the linear residual. Three mutants
  that deleted or misdirected those writes survived every test, because each test ran with a fixed
  forcing term and so read none of the fields. A final status cannot show a stale record that only
  changes the next inner tolerance. For every field that a step writes and only a later step reads,
  run two steps or more with a consumer that reads it, and compare the later step's value with one
  computed by hand from the earlier step's record (KM verify 2, the solver package)
- **[NM-70]** **an order that a page states for a whole family, where the members differ:** a branch added a
  linear-order test that asserts `2s` for Lobatto IIIF and IIIF̄ and `2s−2` for IIIG. The audit
  page's sentence "the construction gives linear order 2s" stayed, both critics passed it, and a
  review bot found it after the pull request opened. When a branch asserts an order per member,
  grep every page for the family's name beside "order", and check each sentence member by member
  and for which order it states, classical or linear (H fix 3, *a stability-diagnostics plan*,
  the integrator package)
- **[NM-71]** **the arithmetic that a fix adds, judged only against the reproducer it closes:** a fix that
  rescales, lifts or guards a value writes new quotients, products and exponent shifts, and these
  reach extreme ranges that the reproducer does not. An exponent shift added against a `Float16`
  overflow in BiCGStab formed `α / ω` and `ω` before the shift, so the overflow moved two lines; a
  subnormal lift of the right-hand side ignored pivot growth and returned `x = 0` with SUCCESS where
  the base was exact; an alias guard missed an overlapping view. In one week CodeRabbit found a
  defect in the fix commit itself on ten pull requests, each after the verify critic had passed the
  fix. Probe every expression that the fix adds on *Hostile inputs* in `evidence.md`, in each
  precision the part claims, as round 1 probes a new line, and compare it with the base on the same
  input (KM, SN and S4 after the pull request opened, the solver package)
- **[NM-72]** **a datum that the method accepts in several forms, tested in one form per option:** a
  continuation took its parameter datum as a vector, a callable or an in-place map. The callable
  skipped the parameter map, so a mapped homotopy reached a wrong root with SUCCESS; a map that
  mutated and returned one vector left the end parameter pointing at its last value; a callable that
  returned a CPU array failed under a device iterate. Each form passed its own testset. List the
  forms that the signature accepts and the options and back ends that read the datum, and run each
  form through each of them, with a check of the result, not only of the absence of an error (CO
  after the pull request opened, the solver package)
- **[NM-73]** **a rejection sampler whose acceptance region a parameter can empty or shrink:** a draw of
  `|v| ≤ V` from a normal never returns at `V ≤ 0` and does not finish at `V = 1e-12`, so the box
  guard that runs after the draw is never reached. Check the parameter before the draw, and refuse
  a parameter whose acceptance probability falls below a stated floor (I rounds 1a and 1b, *a
  rework of particle-remapping examples*)
- **[NM-74]** **a guard computed from a quadrature on a fixed number of cells:** a midpoint rule on 10 000
  cells over `[-V, V]` misses the mass of a normal for `V ≳ 4e4`, so a floor on that mass refuses a
  box the sampler takes at once. Run a guard's input at both ends of its range, the large end too
  (I verify 2, the same plan)
- **[NM-75]** **a step count converted to `Int` from a floating-point input:** `Int(T/Δt)` throws an
  `InexactError` for `T = 1e20`, not the part's `ArgumentError`. Bound the count before the
  conversion (I round 1b, the same plan)
- **[NM-76]** **a scalar parameter checked before its conversion to the element type:** `big(10)^400` passes a
  finiteness check and is stored as `Inf`; a positive `1e-46` is stored as `0f0` in `Float32` and
  selects the case of exactly 0 in silence. Convert first, check the converted value, and refuse a
  positive input that rounds to 0 where 0 selects another method (M1 round 1b, the same plan)
- **[NM-77]** **a relative measure whose scale is a total of the input:** with every velocity zero, the scales
  `Σ m|w||v|` and the kinetic energy are zero and the measure is `Inf`. State the domain where the
  scales are positive in the statement (I round 1a, the same plan)
- **[NM-78]** **a test that pins the class of a dense solve on a matrix that is singular in exact arithmetic:**
  where lattice columns sit on grid nodes, a constraint matrix loses rank (24 of 32) and its Schur
  matrix has a smallest LU pivot near `1e-18`. Whether that pivot rounds to zero, so that `\`
  throws `SingularException`, depends on the CPU and the BLAS kernel: macOS and some x86 runners
  passed, other x86 runners threw, on the same head. A local pass is no evidence. Compute the rank
  of the input in the test, accept both classes on a rank-deficient case with the exception named,
  pin the class only on a full-rank case, and read every CI runner before the critic (L1, found in
  CI after verify 2, the same plan)
- **[NM-79]** **a text check that counts a name with a fixed-string match:** `grep -cF 'function plan'` also
  counts `function plans`, so a new name that extends a counted one fails the check while the
  counted function is still defined once. Count a name with a word boundary, and run each count
  check on the head after every rename (L1 verify 3, the same plan)
- **[NM-80]** **a computed property stated without the problem class that its derivation assumes:** the order
  conditions of a Runge–Kutta tableau read the row sums `A𝟙`, not the stored nodes `c`, so the
  computed classical order is the order on an autonomous problem; a page stated it unqualified,
  and where `c ≠ A𝟙` the order on `y' = f(t, y)` can be lower. In the same way, a docstring said
  that the amplification matrix of a pair depends on the step `ν` alone, which holds only in the
  scaled variables `(ωq, p)`. Name the problem class, the variables and the endpoints of an
  interval in each sentence that states a computed property, and check each against the code
  path that computes it (G, a review after verify 3, and F, after the merge, *a Runge–Kutta
  diagnostics plan*)
- **[NM-81]** **a cell formatter that writes a high-precision infinite value through a `printf` format:** an
  error constant of `BigFloat` `Inf` went through `%.4g`, while the decided format writes "∞". The
  tests built the cells through the generated pages, which hold no infinite value, so every test
  passed. Convert once to the display type, test `isinf` on the result, and call the formatter
  directly with an infinite and a zero value (G, the finish after verify 2, the same plan)
- **[NM-82]** **a precision test that compares a function with itself at a higher precision:** a step that
  rounds through a fixed precision, such as `Float64.(x)` inside a `BigFloat` routine, gives the
  same values at 256 and at 512 bits, so the comparison cannot fail on it. The mutant survived that
  test, and an `≈` against `Float64` closed forms, with the default `rtol` of about `1.5e-8`, did
  not see it either. Compare with an exact reference at the working precision, such as a closed
  form, within a bound near its `eps` (T round 1b, the same plan)
- **[NM-83]** **a test of a clamp or a guard that starts where the clamped and the unclamped paths agree:** a
  Newton wrapper clamped a negative iteration cap to 0, and its test started at the root, where 0
  steps and 1 step return the same iterate. A mutant that clamps to one step survived the whole
  testset. Start such a test where one step changes the result, off the root, and keep the case at
  the root beside it (NI1 verify 2, *Port the solver consumers to the solver package*)
- **[NM-84]** **a measurement column that reads a field the code under test never fills:** a script printed the
  maximum multiplier of a projection from the solution's `λ`, which the projection never writes,
  so the column read zero for every method, and the report built a finding on it. Before a column
  goes into a table, run it on a case where the value is known to be nonzero, such as a method
  that the projection must correct, and read the value from where the solver keeps it (R3 round
  1, *a Runge–Kutta diagnostics plan*)
- **[NM-85]** **a source change whose old meaning a docs test asserts:** a branch changed what `rtol` of a
  stability decision means, and a fixture in `docs/test/` that a page generator calls still
  asserted the old meaning. The suite stayed green, the critic passed the head, and only CI's
  Documenter run failed. Where the diff changes a function that a docs generator or a test under
  `docs/` calls, check the pull request's Documentation workflow, its tests included, and count a
  PASS without that run as an open gate (R4 verify 2, *a Runge–Kutta diagnostics plan*)
- **[NM-86]** **a wrapper that widens coordinate or derivative-order arguments and forwards them unchanged:** an
  evaluator on `(x::Real, y::Real)` or `d::NTuple{2, Integer}` throws `MethodError` on `(0, 0.5f0)`
  or `(Int32(1), Int32(0))` when the inner routine needs one coordinate type or `Int` orders. Call
  `promote(x, y)` and `Int.(d)` before the inner call. Test mixed coordinates and `Int32` order
  tuples (PS1 round 1, *a spline-MHD plan*)
- **[NM-87]** **a relative constraint or gauge check on a zero-mean-projected field:** after a projection
  subtracts a nonzero constant `P0`, the field holds only `O(eps(T))` cancellation noise. The ratio
  `abs(dot(iota, p)) / (norm(iota) * norm(p))` then reaches `O(1)`, while a nonzero field or
  `P0 = 0` passes. Floor the denominator with the pre-projection or unit-state scale. Test a
  projected nonzero constant and a pure-pressure state (M7 round 1 and verify 2, the same plan)
- **[NM-88]** **an affine coordinate-map test on a square shifted domain or a one-coordinate component:** a
  square domain (`Lx == Ly`) or a component `B(x)` independent of `y` hides axis-scale swaps
  (`sx`, `sy`) and duplicate-axis scales (`sy = sx`). Test on a shifted domain with `Lx != Ly`.
  Evaluate a component that depends on each coordinate separately (M8 round 1b, verify 2 and verify
  3, the same plan)
- **[NM-89]** **a sparse SPD operator assembled in `Float32` before a cast to `Float64` for CHOLMOD:** the sum
  `M + c^2 * C' * M2 * C` in `Float32` rounds away `M` at large `c`, so the cast matrix loses
  positive definiteness or rank in silence. Promote the sparse factors to `Float64` before the sum.
  Check `issuccess` on `cholesky(Symmetric(S); check = false)`. Test large `c` in `Float32` (M8
  round 1, the same plan)
- **[NM-90]** **a widening helper that promotes an integer input with `float(V)` for a `BigFloat` output:**
  `float(Int64)` returns `Float64`, so an `Int64` vector paired with a `Vector{BigFloat}` output
  passes a precision guard (`256 >= 63`) while intermediate scratch runs in `Float64`. Promote with
  `promote_type(T, eltype(out), float(V))`. Test an `Int64` input into a `BigFloat` output against
  exact `BigFloat` arithmetic (M9a verify 2, the same plan)
- **[NM-91]** **an unconstrained consistent `L²` B-spline projection of sharp positive features:** on a coarse
  or high-degree mesh, Gibbs undershoot drives the projected spline negative even where the target
  is positive everywhere. A width clamp hides the sample distribution and still fails on coarser
  meshes or higher degrees. Split the target into a consistent `L²` background and a non-negative
  lumped-mass `L²` excess, with a total-lumped fallback for negative excess. Test positivity across
  coarse meshes and spline degrees (M9c round 1, the same plan)
- **[NM-92]** **an outcome class outside the decided set, with no record:** a benchmark's *Done when* listed
  the outcome classes that its sweep may give, and the sweep gave 84 `DomainError` cases, a
  `cos(Inf)` in an extrapolation. No `KNOWN_ISSUES.md` entry named the class, and neither the
  builder nor the critic saw it; the dispatcher found it. The builder counts every outcome class of
  the run, compares the counts with the decided set, and records each class outside the set before
  round 1 (NI2d, *Port the solver consumers to the solver package*)
- **[NM-93]** **a measurement that reads a solver's iterate or parameters after a driver returns:** a driver
  such as `integrate` advances the solver's state past the step that the measurement means, so the
  read sees another state. The residual read there was 5.40 against a final `fnorm` of 7.06e-15,
  and the Jacobian rank was that of another system, 12 of 13 in place of 5 of 13. Record the
  quantity inside the solve, through a callback, such as a `jacobian` callback that keeps the last
  Jacobian, and check that the recorded residual equals the solver's reported `fnorm` (NI2c,
  *Port the solver consumers to the solver package*)
- **[NM-94]** **a squared scale or inverse temperature (`T^2`, `inv(T)^2`) inside a mobility matrix and its
  paired affinity:** forming `T^2` and `inv(T)^2` separately overflows for `T > sqrt(floatmax)`
  or `T < inv(sqrt(floatmax))` into `0 * Inf = NaN` even on a uniform equilibrium. Cancel one
  power of `T` analytically between the mobility and the affinity, and test uniform states below
  `inv(sqrt(floatmax))` and above `sqrt(floatmax)` in `Float32` and `Float64` (MT2 round 1,
  *a metriplectic MHD plan*)
- **[NM-95]** **a `(mantissa, exponent)` dual or hyperdual routine that converts an intermediate back to a
  plain float:** reverting to a plain float inside `hypot`, `/`, `inv` or `^` re-introduces
  subnormal underflow and overflow on opposite-exponent inputs, and an unguarded `0 * Inf` or
  `0 * NaN` tangent poisons every derivative. Keep `(m, e)` form through every normalisation step,
  guard zero tangents, and test opposite-exponent `Float32` and `Float64` states (MT3 rounds 2
  and 3, the same plan)
- **[NM-96]** **a scaled product `a * b / scale` rescaled by dividing one factor or the larger factor:**
  dividing a single factor underflows when `scale >> 1`, and dividing the larger factor overflows
  when `scale < 1`. Split `scale` across both factors with exponent-balanced `ldexp` shifts, and
  test both `scale >> 1` and `scale < 1` in `Float32` and `Float64` (MT4 round 4, the same plan)
- **[NM-97]** **a pre-commit finiteness guard that checks operands rather than the committed value:** checking
  `all(isfinite, x)` and `all(isfinite, dx)` misses `x + dx` overflowing to `Inf` when `x` sits
  near `floatmax(T)`, writing `Inf` into caller buffers and returning `SUCCESS`. Validate the
  computed committed array before mutating caller output buffers, and test `x` near `floatmax(T)`
  with disjoint and aliased buffers (MT4 finish, verifier, the same plan)
- **[NM-98]** **congruent diagonal density scaling `D ∝ (n / n_max)^(-1/2)` inside matrix-free PCG under high
  contrast:** under contrast `C = n_max / n_min`, `D` spans `[1, C^(1/2)]`, so quadratic inner
  products `p' * A * p ~ D^4 ~ C^2` overflow `floatmax(T)` above `C ~ sqrt(floatmax(T))`. Centre
  `D` around `1` by a power-of-two shift, and test contrasts above `sqrt(floatmax(T))` in `Float32`
  and `Float64` (MT5 round 2, the same plan)
- **[NM-99]** **a multi-term inner-product invariant check scaled by one shared `(sA, sB)` across all pairs:**
  when field pairs differ by large exponents, one shared scale flushes the smaller pair into
  subnormals or zero and turns a corrupted residual into a silent `(true, 0.0)` pass. Scale each
  inner-product pair independently by its own power-of-two exponent before combining at the maximum
  exponent, and test opposite-scale states with one corrupted component (MT6 rounds 3 and 4, the
  same plan)
- **[NM-100]** **a power-of-two rescaling `ldexp(x, k)` of an input that may carry a dual-number tangent:**
  `ldexp` scales the primal and every partial by `2^k`, so a rescaled primal of order `1` still
  overflows the intermediate dual products near `floatmin(T)` and on subnormals. Extract the plain
  primal (in pure `Base` where `ForwardDiff` is not a dependency), rescale and evaluate on plain
  floats, and propagate the first-order tangent analytically through the unscaled derivatives. Test
  `ForwardDiff` at `(3.0e-308, 1.0e-306)` and `(2.0f-38, 1.0f-36)` and on subnormals (MT1 verify 2,
  the same plan)
- **[NM-101]** **a no-mutation test that snapshots an uninitialised output buffer:** `similar(u)` can hold `NaN`
  bit patterns from recycled memory on another runner, so `out == out_snap` compares `NaN == NaN`
  and fails intermittently, in CI only. Fill the buffer with a finite nonzero sentinel before the
  snapshot (MT1 verify 2, the same plan)
- **[NM-102]** **the error path of the second of two symmetric substeps:** a Strang step with two half kicks
  has an overflow check, a label and a rollback in each, and the tests drove only the first to
  overflow. A critic passed the branch; the gate's named mutant that changed the second kick's
  label survived. Drive every substep that carries its own guard to its failure, and assert its
  label and the bit-exact rollback (E3 verify 2, *the coadjoint-orbit extension of a Vlasov
  solver package*)
- **[NM-103]** **a conservation bound whose drift grows linearly with the step count:** about `8.5 eps` per
  step, so a bound of a fixed multiple of `eps` holds up to a run length and fails past it. State
  the step count in the clause, scale the bound with it (`c · n · eps(T)`), and add a run long
  enough to show the growth (E3, advisor Q5, the same plan)
- **[NM-104]** **an invariant on the branch that truncates or caps the state:** a step that drops the rank of a
  start above `rmax` must still keep the mass, and every test started below the cap, so the branch
  ran in no test. Start one test above each cap and assert every invariant there (E4 verify 2, the
  same plan)
- **[NM-105]** **an invariance test on a state cut to a rank between two nearly equal weights:** the kept
  subspace depends on rounding there, so two states that agree in exact arithmetic differ by far
  more than `eps`. The cut at rank 6 lay between weights that differ by 0.9 % of the largest. Once a
  dense factor replaced the separable one, the test passed on the local machine and failed on some
  x86 runners. Compare the uncut states, with a bound from the backward error of the factorisation,
  or cut at a measured gap (M5b round 2, *Develop bracket-based Vlasov methods for small
  computers*)
- **[NM-106]** **an invariant bounded by a multiple of `eps(T)` after steps of an iterative implicit solve:** a
  solve that stops at a residual relative to `‖b‖` has a relative forward error of up to `‖A⁻¹‖`
  times that residual times `‖b‖ / ‖x‖`, and this ratio grew from 260 at step 10 to 1.0e4 at
  step 15. One passing run does not prove the bound: a run at 124 `eps` met the bound of 839 `eps`,
  and one-ulp changes of its start broke it in 13 of 600 draws on the base. Measure the ratio over
  the run, assert where it leaves a margin, and repeat the check over one-ulp draws before the
  critic (M5b round 2, the same plan)
- **[NM-107]** **one round-off bound for several components, taken from the largest of them, that selects a
  shortcut:** a uniform component of 1e15 made a component that varies by 1 pass as uniform, the
  constructor took the path of a constant potential, and the energy came out at 0.58 in place of
  0.37. No critic of three rounds tested it, and the dispatcher dismissed the review comment because
  no mesh resolves such a shift; a flat profile along the large component needs no resolution. Give
  each component its own bound, and test a large uniform component beside a varying one of order 1
  (M5b, review of the pull request, the same plan)
- **[NM-108]** **a branch-free formula that selects with a multiplicative factor at a point a model produces
  exactly:** `sign(x)`, `flipsign` or `min` at `x = 0` has a zero derivative there, so the curvature
  is lost. A logistic factor selected by `sign(x)` gave a second derivative of SiLU at `0` of `0`
  in place of `1/2`, symbolically at `+0` and through nested `ForwardDiff` at `-0.0`, and every
  selector tried failed at one signed zero. Put `abs` only inside an exponent, and test the second
  derivative at `+0` and `-0.0` and a Hessian of `σ(w x + b)` at `x = 0` with `w < 0` (ANN1
  verify 2, *a variational PDE integrator plan*)
- **[NM-109]** **an intermediate that overflows on the way to a finite result, under automatic
  differentiation:** the value survives (`x / (1 + Inf) = 0`, `y - abs(y) = -Inf` inside an
  exponent), but a dual partial forms `Inf / Inf` or `0 · (-Inf)` from a constant carried with zero
  partials, so the derivative is `NaN` where the true one is about `0`. Form each intermediate so
  that it overflows only where the result does (`y / 2 - abs(y) / 2`), and test the first
  derivative at `-floatmax(T)` and just beyond each overflow threshold in each precision (ANN1
  rounds 1a, 1b and verify 3, the same plan)
- **[NM-110]** **a relative accuracy bound stated "wherever the reference is normal":** gradual underflow loses
  relative accuracy already where an intermediate such as `e^{βx}` is subnormal while the result
  is still normal, a band of `5` to `7` in `βx` below `log(floatmin(T))`, with up to `46` ulp in
  `Float32` and `291` in `Float64`. State the bound on the intermediate's normal range, and the
  mixed bound `eps · max(|ref|, 1)` everywhere (ANN1 round 1a, the same plan)
- **[NM-111]** **a continued run held to the tolerance of a single run:** a run split at step `n` and
  continued differs from one run over all steps by a few ulp at the restart, and a step that
  feeds its own round-off forward, such as a projection that carries its last correction,
  doubles that difference at each step (`29.5 eps` measured against a bound of `8 eps`).
  Derive the bound from the growth per step, such as `8 · 2^(n_steps - n) · eps`, and check that the defect
  the test guards against still lies far outside it (build round 2 of the integrator package's
  projection reset, *Redesign the solver interface of the integrators' base package and the
  integrator package*)
- **[NM-112]** **a test or benchmark fixture whose initial field places a grid velocity on a periodic wrapping
  discontinuity:** when simultaneous zero field and zero forcing hold a Nyquist velocity at the
  Brillouin zone boundary `-Vmax`, a 1-ulp round-off sign flip across Julia versions or platforms
  wraps the velocity to `+Vmax`, flipping the sign of a linear moment (such as the `k = 0`
  current) and turning a time-reversibility or base-vs-head check into an `O(1)` jump while
  quadratic energies stay unchanged. Shift the initial field off the boundary with a
  divergence-free offset and guard the fixture with a `±eps(T)` perturbation before reversal
  (E round 1 CI, *a Vlasov-package audit plan*)
- **[NM-113]** **a hand-rolled norm replaced by `LinearAlgebra.norm` in `Float16` or near the square root of
  `floatmin(T)`, or widened through `Iterators.map` on an empty view:** on Julia 1.13,
  `LinearAlgebra.generic_norm2` squares `Float16` entries and narrow subnormal-square ranges
  (`1e-23..1e-20` in `Float32`, `1e-161..1e-155` in `Float64`) before widening, losing relative
  accuracy, while `LinearAlgebra.norm(Iterators.map(Float32, @view x[1:0]))` throws `MethodError`
  because the generator has `eltype === Any`. Widen `Float16` inputs with a typed fallback or guard
  empty views, and test both empty views and subnormal-square magnitudes in every precision the part
  claims (S11 and S12 round 1, an MHD package's audit plan)
- **[NM-114]** **a positivity guard `x > zero(R)` assumed to reject zero-primal `ForwardDiff.Dual` inputs:**
  under `ForwardDiff` 1.5, `<` compares `(value, partials)` lexicographically, so
  `ForwardDiff.Dual(zero(T), one(T)) > zero(Dual)` evaluates to `true` and reaches `exponent` or
  `log` with a zero primal, throwing `DomainError`. Check the primal value (`ForwardDiff.value` or
  `floor`/`ceil` in pure `Base`) and probe every positivity guard with `ForwardDiff.Dual(zero(T),
  one(T))` in `Float64` and `Float32` (S11 round 1a, an MHD package's audit plan)
- **[NM-115]** **a `ForwardDiff.Dual` tag written as a bare type literal, or a setup probe that checks
  `x isa Real && !(x isa Bool)` on dual returns:** an unregistered bare tag type fails with
  `DualMismatchError` when a user callback calls `ForwardDiff.derivative` inside the dual
  evaluation, while `ForwardDiff.Dual{Nothing, Bool, 1}` and a foreign-tag `Dual` satisfy
  `Real && !(x isa Bool)` and fail only at runtime. Register every internal tag with
  `ForwardDiff.Tag(f, V)`, test nested `ForwardDiff.derivative` callbacks, and probe setup guards
  with `Dual(true, false)` and a foreign-tag `Dual` (S13 pre-critic and round 1, an MHD package's
  audit plan)
- **[NM-116]** **an overflow or underflow guard removed as unreachable from a uniform-mesh bound:** a
  quadrature-node guard such as `1 / R^3` that cannot overflow on a uniform mesh triggers on a
  strongly graded non-uniform mesh whose first cell sits near `1e-103` (`Float64`) or `1f-13`
  (`Float32`) while the domain endpoint stays `O(1)`. Probe every mesh-geometry guard on a graded
  non-uniform mesh before removing it, and keep a graded-mesh test beside uniform-mesh cases (S12
  rounds 1a and 1b, an MHD package's audit plan)
- **[NM-117]** **a quantity held in a converted form and converted back, in place of a fresh evaluation:** a step
  reused the held gradient for the slope of a line search. The gradient was held as a lift, and the
  way back to the tangent vector amplified round-off, where the spec said that both slopes carry the
  same error. Against a `BigFloat` pairing, the held slope had a median relative error of `3.5e-4`
  and the evaluated one `7.6e-6`, in `Float32`, for one method on ill-conditioned points, while the
  test at well-conditioned points agreed to `100 eps`. Measure both forms against a higher precision
  on ill-conditioned inputs before the spec calls the difference round-off, and decide the accepted
  loss there (B, before round 1, the optimiser package)
- **[NM-118]** **a record of evaluated points keyed by the step length along the present direction, and cleared
  when the direction changes:** where the new direction is a multiple of the old one, the same
  points come again under other step lengths, and up to three were evaluated twice. Decide in the
  spec whether "no repeated evaluation" means per step length or per point, and probe a direction
  that is shortened after a non-finite value and then rejected (B round 1b, the optimiser package)
- **[NM-119]** **a condition on a flow that is tested at the initial data only:** the solution can leave the
  condition later. Test it along the run, or state the time up to which it holds (C1b, a package of
  PDE integrators)
- **[NM-120]** **an array of the caller that is checked by its count and not by its form:** another shape with
  the same number of entries passes the check. Compare the size in each dimension (V1a, a kinetic
  package)
- **[NM-121]** **a test that reads a scale or a time back from the code under test:** a wrong value there moves
  the expected result with it. Write the value into the test, or compute it from the inputs (O1a, a
  package of nonlinear integrators)
- **[NM-122]** **a tolerance rule for grid points that is applied to quadrature nodes:** the two sets have
  different spacing and round-off. Derive the rule for the points that it is used on (N2a, a package
  of PDE integrators)
- **[NM-123]** **a vector that a caller's function gets at every step and can change:** the write reaches the
  state of the method. Pass a copy or document the ownership, and test with a function that writes
  into its argument (C1c, a package of PDE integrators)
- **[NM-124]** **a best fit from one start that is taken as the smallest distance to a nonlinear set:** the
  fit can stop in a local minimum, and a ratio to it is then too small. Use several starts, one of
  them the state of the run, and call the result a bound (C1c, a package of PDE integrators)
- **[NM-125]** **round-off of a path that grows with its refinement:** a finer path adds more terms, so the
  error rises again below some step. Decide the floor in the spec, and test one refinement past it
  (V1b, a kinetic package)
- **[NM-126]** **a refinement loop whose start equals its cap, or which stops on two values that agree by
  aliasing:** the first runs no refinement and reports success, the second stops at a wrong value.
  Test a start at the cap, and an input that aliases on the first two levels (V1b, a kinetic package)
- **[NM-127]** **time-dependent code that is tested on autonomous problems only:** a stage evaluated at the
  wrong time changes nothing there. Include one problem whose right-hand side depends on time (O1b, a
  package of nonlinear integrators)
- **[NM-128]** **the highest mode of a grid treated as the Nyquist mode when the number of points is odd:** an
  odd grid has no Nyquist mode. Test an odd and an even size (V1c, a kinetic package)
- **[NM-129]** **a test that loops over "each law" and leaves out the one law with a method of its own:** the
  special method is the one that most needs the test. Build the list from the code, or assert its
  length (C1c-2, a package of PDE integrators)
- **[NM-130]** **a drift measured from data that the scheme does not start from:** the error of the initial
  projection is then counted as drift. Take the initial discrete state as the reference, and give
  the projection error its own column (C1c-2, a package of PDE integrators)
- **[NM-131]** **a verdict rule that is tested on complete tables only:** a missing, failed or unconverged
  row takes another path through the rule. Test it with each kind of incomplete table (V3a, a kinetic
  package)
- **[NM-132]** **a tolerance per unit of time that is applied to steps of unequal length:** the last or a
  shortened step gets another tolerance than was meant. Test a run whose final time is no multiple
  of the step (V3a, a kinetic package)
- **[NM-133]** **an `svd` with divide and conquer that throws on a finite matrix:** the default algorithm can
  fail to converge where the one with QR iteration does not. Decide the fallback in the spec, or let
  the error name the matrix (V3a, a kinetic package)
- **[NM-134]** **a zero coefficient times an overflowed square:** `0 * Inf` is `NaN`, although the term is
  absent. Skip a term whose coefficient is zero, or scale before the square, and test the zero
  coefficient at the end of the range (O1c, a package of test problems)
- **[NM-135]** **a test of a maximum over parts whose bad value also moves the mean:** a mutant that takes the
  mean in place of the maximum still fails the limit and is not seen. Choose a bad part that leaves
  the mean inside the limit (N2c, a package of PDE integrators)
- **[NM-136]** **a warm-up run at one size where the size of the problem selects the compiled method:** the
  number of colours of a sparse Jacobian sets ForwardDiff's chunk size, which is part of a type, so
  a timed run at another size compiles. For one method of 17 cells this was 6.8 s. Warm up each
  timed size, and record the compile time of each timed row (N2c, a package of PDE integrators)
- **[NM-137]** **a change since the start that is measured by a run restarted at each output time:** each
  restart resets the reference, so the change over the whole run is lost. Carry the initial value
  through the restarts, and test a run with two output times (E1a, a kinetic package)
- **[NM-138]** **a rule that is tested by direct calls, while the function that passes it its values has no
  test:** swapped or wrong columns go unseen. Test the table function on a fixture whose answer is
  known (E1a, a kinetic package)
- **[NM-139]** **two error scales with the same value in a fixture:** a mutant that uses one for the other
  survives. Give each scale of a fixture its own value (E1a, a kinetic package)
- **[NM-140]** **a bound that an option brings, applied on the shared path:** an upper clamp of the damping
  after an accepted step was meant for the new update rules, but it also acted on the default method,
  which can start a step above the bound after a stalled step. The default iterates changed, and no
  test started there. Apply the bound only where the option is set, and test a default step that
  starts outside the bound against the formula of the base (G4 round 1, *the solver package*)
- **[NM-141]** **an allocation reading of a solve that takes no step:** `solve!(solver, x₀)` writes the root
  into `x₀`, so the warm-up call moves the start to the root, and each measured call returns after
  0 steps. The reading is 0 bytes also when each step allocates, and later cases that share `x₀`
  start at the root too. Restore the iterate from a start that no call writes, and assert that the
  measured solve takes steps (G4 verify 2, *the solver package*)
