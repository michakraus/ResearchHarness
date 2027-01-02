# A type or an interface — evidence

Full mechanisms, remedies, and attributions for `type-or-interface.md`. Search by ID (`[TI-NN]`).

- **[TI-01]** an argument of another integer type, such as `Int32`, where the code widened `Int`
- **[TI-02]** **a view that shares a mutable cache with the object it wraps, run more than once:** a
  single-run test cannot see state that a step reads from the previous step and that no run
  resets. A second run or a second view starts from the first run's last state. An ensemble's
  member views of a projection integrator shared its cache, and two of the projections read the
  last step's multiplier at the first step of the next member, which then ended `Success` off its
  own run by 7.6 %. Run the same object twice, run two identical members, and compare each result
  with a fresh run (round 1, *the member view of the integrator package's projection integrator*)
- **[TI-03]** **a call that clears state and then validates a later argument:** a run that resets the caches
  it carries from the previous step, and only then builds a step whose constructor rejects a
  forwarded keyword, throws with the state lost. A caller that catches the error and continues
  the earlier run then starts from cleared state. Put every check and every constructor that can
  throw before the first write, and test a refused call followed by a continuation against one
  uninterrupted run (review after the critic's PASS, *the run-start reset of the integrators'
  base package*)
- **[TI-04]** a concrete storage type passed through `Type{<:X{T}}`, which a method may ignore
- **[TI-05]** **a keyword that a method forwards to a sub-call whose result it returns as a field:** a test
  that reads the field only at the keyword's default cannot see the keyword dropped. A pair's
  `computed_order` returned each tableau's own result as `q` and `p`, and both mutants that left
  `rtol` out of those calls survived, because every test of `q` and `p` used the default `rtol`.
  Read the forwarded fields at a non-default value that changes them (B round 1a, *the order
  diagnostics of a tableau package*)
- **[TI-06]** **a guarantee stated for a method that another package's entry point wraps:** a method of a
  generic of the base package refused a second save into a group that held a list, and the
  changelog stated the refusal for the file-path form too. That form, in the base package's
  extension, opens the file with the default `mode = "w"`, which truncates it, so the method
  never sees the first list and the refusal never runs. No test or critic of the part called the
  wrapping entry point with its defaults; a review of the pull request found it. Call every
  entry point that forwards to the method with its own defaults, and state each guarantee only
  for the forms where it holds (PM1, after verify 2, *the particle package*)
- **[TI-07]** **an occupied check that tests only some of what the writer creates:** a check that refuses a
  target before any write looks for the objects of a layout, while the writer also creates a
  marker of another kind, such as an attribute, a lock file or a key. A target that holds only the
  marker passes the check, and the writer fails at the marker after everything else is written.
  A trajectory's constructor checked a group for its six datasets and groups, then wrote the
  attribute `nstored` last; a group that held only that attribute was left with every object and a
  stray counter. Check for every name the writer creates, of every kind, and test a target that
  holds only the marker (PM3 round 1b, *the particle package*)
- **[TI-08]** every structured leaf of a container, such as a skew-symmetric or a triangular leaf beside the
  symmetric one
- **[TI-09]** **a validity check written against an interface wider than the arithmetic that uses the
  value:** `applicable(length, x)` accepts the string `"ab"` as two values, and `x isa Number`
  accepts a complex value; the first runs with `convert(Float64, 'a') == 97.0` and no error, the
  second throws `InexactError` at the conversion to the real element type wherever the imaginary
  part is not zero. Check what the arithmetic needs (`Real` entries), and test a string, a complex
  scalar and a complex vector (I2 verify 2 and the finish after verify 3, *Revive the
  multisymplectic package*)
- **[TI-10]** a device array under `allowscalar(false)`
- **[TI-11]** a device claim read from a `JLArray` run, for a method that factors a small block with `lu!` and
  `ldiv!`: a `JLArray` raises "Scalar indexing is disallowed" there, because JLArrays has no `lu` and
  `inv` fails the same way, while Metal supplies an `lu!` and runs the method. A `JLArray` failure
  shows no device limit and a `JLArray` pass shows no device support, so a `KNOWN_ISSUES.md` entry
  that says "host only" can be false on Metal. Measure the claim on Metal through Kaimon, against a
  dense host reference and not a host twin of the same code, and put the Metal row in
  `test/devices/metal.jl` (A round 1 and the pull-request review, *Implement multi-modal symplectic
  autoencoders*)
- **[TI-12]** the precision of a device: Metal has `Float32` only, and a `Float64` array or scalar raises an
  error. Query `KernelAbstractions.supports_float64(backend)`; do not hardcode a default. Metal has
  no `qr` and no `svd` on an `MtlArray` (the solver package's capability spike)
- **[TI-13]** **an option, off by default, stored as a `Bool` field of a struct that a device kernel takes:**
  the kernel then holds the code of the option also where it is off. In the solver package a large
  `ComplexF32` kernel stopped compiling with the default options, with an internal error of
  Apple's compiler in 4 of 4 runs, where the base compiled in 7 of 7. No host test can see this.
  Carry the option as a type parameter, and run the existing device tests on a real device before
  the critic, not only the new one (C before round 1, *Redesign the optimiser package*)
- **[TI-14]** a mutable static array offered as an iterate: `x + α * d` and `map` on an `MVector` or an
  `MMatrix` return a new mutable array, which the heap holds, so no method makes it `isbits` or
  allocation-free while the type stays (L-a round 1, *Design the solver package*). A plan that lists
  `MMatrix` among the iterates of a zero-allocation clause is naming the in-kernel storage that a
  storage spike decided; the clause belongs on the immutable form (`SVector`) alone, and a mutable
  static array that is an iterate for the call form carries no allocation promise.
- **[TI-15]** a non-`isbits` element type, such as `BigFloat`, on a path that builds an `MMatrix`: StaticArrays
  refuses `setindex!` on it, so an R1 kernel written for `Float32` and `Float64` has no `BigFloat`
  method (I round 1a, *Design the solver package*)
- **[TI-16]** the backend of a result, not only that it runs: `zero(Y)` of a device point (G5, *Simplify GO and
  GML for 0.9*)
- **[TI-17]** a deleted method of a dependency's function, whose generic fallback then answers with another
  shape, here or in the dependency's own methods (G5, `alloc_h`)
- **[TI-18]** a default accessor on a supertype that one of the package's own subtypes cannot answer (G5,
  `gradient(::BFGSState)`)
- **[TI-19]** a cotangent of the leaf's own structured type, and one of another precision, where the hook asks
  for a leaf of the same type (G7, K17 and K20)
- **[TI-20]** a pullback seeded with the other float type — `back(one(value))` with a `Float64` seed on a
  `Float32` network: one pullback hands back the seed's type at every leaf and the other converts it,
  so the two disagree where the data does not. Decide the seed's conversion per pullback and test
  each precision with a seed of the other type (M1b round 1a, *Simplify the optimiser package and
  the learning package for 0.9*)
- **[TI-21]** a device row checked only against a host twin that runs the same code, so wrong arithmetic passes
  both; and an equality over several storage blocks tested only by changing every block at once
  (G7, verify 2)
- **[TI-22]** a new call in a constructor path that allocates nothing itself but stops the caller from
  inlining, so construction allocates more (G7, K19)
- **[TI-23]** a module loaded by path as a plug-in: one that loads but lacks a required member gives a
  traceback, and one that calls `sys.exit` at import exits with its own code; check the members
  after the load and catch `SystemExit` (N2 round 1, *Unify the agent configuration*)
- **[TI-24]** a plug-in member that the loader checks for presence only, where the spec fixes its type, such
  as "one string": a list or `None` loads and prints its repr (I round 1, *Unify the agent
  configuration*)
- **[TI-25]** a stencil width whose length `(2w+1)^D` overflows `Int`: `w = typemax(Int)` on a 1×1 grid
  reported length 1 (how to write it: `defensive-julia.md` D33) (P10, *Rewrite the reduced basis
  packages*)
- **[TI-26]** an index form that the signature admits and the parent refuses: a single
  `Vararg{Union{CartesianIndex, Tuple, Integer}, N}` `getindex` accepts mixed forms, which the
  `AbstractArray` fallback then rejects with its own `ArgumentError`. Uniform forms per method would
  add the ambiguities the part forbids, so decide the mixed case explicitly (P10, *Rewrite the
  reduced basis packages*)
- **[TI-27]** a function argument that a method only passes on: a method whose parameter is typed
  `rhs::Base.Callable` is not specialised on the function it is given, so its runtime dispatch costs
  bytes that an exact `@allocated` comparison against the caller's typed path sees — 16 to 800 B per
  call — and those bytes depend on what the process ran before. Type the parameter as
  `rhs::F) where {F <: Base.Callable}`; the ast-grep rule `unspecialised-callable` finds such a
  parameter (P41, *Rewrite the reduced basis packages*)
- **[TI-28]** a copy removed by preallocating the result with `similar(operand, …)`: it pins the element type of
  that operand, so a mixed input loses the type the product would have promoted — a Float32 basis with
  finite Float64 coordinates returned `±Inf Float32` instead of a finite Float64 result (how to
  write it: `defensive-julia.md` D2) (P29, *Rewrite the reduced basis packages*)
- **[TI-29]** the scalar-indexing state restored by copying one value into both stores: `allowscalar` writes a
  task-local key and a process-wide default, and `@allowscalar` restores only the task-local key,
  so a test that captures the task-local value alone leaves the default changed for every later
  file in the process. Capture both, write neither, and assert both after the scope (M5,
  *Simplify the optimiser package and the learning package for 0.9*)
- **[TI-30]** a host array mixed into a device broadcast: a `JLArray` broadcast reads a host `Matrix`, so a
  test that compares values on the device cannot see one, and a mutant that allocates the encoding
  on `CPU()` survives. Assert the backend of what the layer produces (M5, *Simplify the optimiser
  package and the learning package for 0.9*)
- **[TI-31]** a parameter set read by position instead of by name: a forward pass that takes the head products
  by their position in a `NamedTuple` gives a different result for the same values in another
  order, where the parent read them by name. Read the fields by their names, and test a parameter
  set whose fields are reordered (M5, the learning package)
- **[TI-32]** a definition between a docstring and its definition, such as a `@noinline` throw helper: it
  takes the docstring, which then documents the helper, and every `@ref` to the name turns into
  an unresolved reference, so `makedocs` fails. Put the helper above the docstring, and run the
  reference check even for a change that reads as prose only, with no `@ref` (M5, the learning
  package; A5, *Rewrite the reduced basis packages*)
- **[TI-33]** a rename of a field that one type carries and another keeps: an item names one architecture, and
  a second type of the same family keeps the old field name, so the family is now named two ways.
  Grep the family for the old name, and record the one the item does not name (M5, the learning
  package)
- **[TI-34]** a batch applied by indexing one sample per step inside a Zygote-differentiated path: the adjoint
  of each `getindex` allocates a cotangent of the whole batch, so one step allocates O(k²) in the
  batch size, and a test at one size cannot see it. Map over `eachcol` of the batch, keep the input
  gradient (no `ignore_derivatives` on the input), and add an allocation-difference test across two
  batch sizes (B2a, the learning package)
- **[TI-35]** a cost premise that times the build of a generated function and never calls it: the run-time
  compilation of the first call is two orders larger than the build, and it lands in the test file
  and in the CI job's `timeout-minutes` instead of in the premise. Time the first call once per
  width, and write the growth into the premise and into the clause that rests on it (P39, *Rewrite
  the reduced basis packages*: 7.2 s to build at `m = 10` against 762 s for the first gradient
  call, so the check that times the build saw neither)
- **[TI-36]** **an allocation reading taken through an entry point that rebuilds its state every call:** each
  call allocates about 32 MB in a few discrete buckets, so a single reading of the per-epoch cost
  moves by a whole bucket, and the difference of two lengths cannot be trusted once. Test the
  public entry and not only the inner function — a reading of the inner one passes while the public
  one is free to stop calling it — take the minimum of ten calls at each of two lengths, and then
  the lesser of two consecutive readings: on the floor one reading failed 1 of 60 and 1 of 240,
  while the lesser of two failed 0 of 120 (P39, verify 2 and the two advisor rulings,
  *Rewrite the reduced basis packages*)
- **[TI-37]** a lookup by name through a view that leaves a field out: `harness get develop` read the
  profile's render values, which omit `develop`, and refused a profile that sets it with "the
  profile has no key 'develop'". Give each reader of a field the view that holds it, and test the
  lookup of every field of the type (B3 critic, *Make the Harness enforce strict Python*)
- **[TI-38]** a constructor that stores the caller's mutable argument while a compiled trace freezes its
  values: a later mutation makes the forward pass and the compiled derivatives disagree. Copy the
  argument at construction, and test a mutation after the compile (B round 1, *Extend the Lagrangian
  network package with the methods of the literature*)
- **[TI-39]** an untyped keyword that a length guard reads and a typed field rejects: a scalar or a tuple passes
  the guard and fails in `new` with a `TypeError` that names a type parameter, not the argument.
  Type the keyword, and match the message, because the unfixed code throws a `TypeError` too (B
  round 1, same task)
- **[TI-40]** **a size guard shared behind methods that dispatch on the shapes of both arguments:** a vector
  beside a matrix misses every method and throws `MethodError`, where the clause promises the guard's
  `DimensionMismatch`, and the pair that the tests try still passes. Dispatch on one argument and
  leave the other `AbstractArray`, so the guard runs first, then test every mixed pair of shapes
  (D verify 3, *Extend the Lagrangian network package with the methods of the literature*)
- **[TI-41]** **a guard that checks the values of an array argument and not its shape:** an `n × 1`, a `1 × m`
  or a vector argument, or a scalar, broadcasts against the `n × m` matrix it is compared with,
  passes the value guard, and throws a `BoundsError` further in; an `n × m × 1` array runs. Check
  `size(x) == (n, m)` at the entry, before the value guard, and test each shape that broadcasts
  (M1 round 1b, *a rework of particle-remapping examples*)
- **[TI-42]** **an index guard written as `i isa Integer && i ≥ 1`:** a `Bool` is an `Integer`, so `true`
  passes and reads as index 1. Decide whether a `Bool` index is refused, and test `true` beside the
  out-of-range and non-integer cases (ANN2 verify 2, *a transfer of nonlinear variational
  integrators*)
- **[TI-43]** **a guard on the entries of a collection of index pairs that checks each entry's values and not
  the collection's type or each entry's length:** a one-element pair `[(1,)]` throws a
  `BoundsError`, and a tuple of pairs `((1, 2),)`, a vector of vectors `[[1, 2]]` or a triple
  `[(1, 2, 3)]` throws a `MethodError`, where the clause promises an `ArgumentError`. Check the
  container type and `length(p) == 2` before the value guard, and test each malformed shape (ANN2
  verify 2, same task)
- **[TI-44]** an order of entries that the tests check only inside one item: a contract check that lists its
  violations property by property, with a `:shadowed` entry before the entry of the same
  property's call, passed every test with each `:shadowed` entry moved to the front of the list.
  Test a fixture whose entries span several items and kinds, such as a throw in an earlier property
  and a shadow in a later one (J6a round 1, *Strengthen the Julia coding layer of the harness*)
- **[TI-45]** a test fixture that defines a function or a type in `Main`: the test files of a group share one
  process, so the binding stays for every later file and can change what a later check reads. Run
  a check that needs a definition in `Main` in a fresh process (`Base.julia_cmd()` with the active
  project), and keep the other fixtures in the test file's own module (J6a round 1, same task)
- **[TI-46]** a report that names the place where a fact is seen, not where it comes from: a check that walks
  a submodule and its parents named the module that held the binding, so a submodule with `using
  ..Parent: name` read as the module that defines its own `name`. Name the owner
  (`parentmodule(f)` of the bound function), and test a binding that a module imports from its
  parent (J6a round 1, same task)
- **[TI-47]** **a comprehension or a closure that captures a variable the enclosing loop reassigns:** the
  variable becomes a `Core.Box`, and every operation on it infers `Any`, while the return type can
  still infer, such as `Bool`, so an `@inferred` test passes. Two such sites of the first design
  passed the critics, and the branch verifier found each after a PASS, at the cost of an
  arbitrator ruling and a fix round each. Write the step as a broadcast or a library call, such as
  `LinearAlgebra.diag`, and add a testset that scans the lowered code of every method of the file,
  `!occursin("Core.Box", string(Base.uncompressed_ir(m)))`, with an anti-vacuity assert on the
  count of methods and on named methods; it runs on Julia 1.12 and 1.13 (C verify 2 and verify 3,
  *a stability-diagnostics plan*)
- **[TI-48]** a positional argument of a Makie recipe that the caller replaces after the plot is made: Makie
  0.24 stores each argument with its concrete type, so `p[1][] = x` with a value of another
  concrete type, such as a tableau of another stage count, throws a `MethodError` from
  `ComputePipeline` (``Cannot `convert` an object of type``), while a value of the same type
  recomputes. Decide the edge in the spec (a documented limit or a looser argument type), and test
  both a same-type and an other-type replacement (E round 1, both critics, *a stability-diagnostics
  plan*)
- **[TI-49]** **an element type predicted for an element type `T` that is not concrete:** `typeof(one(T) / 1)`
  throws a `MethodError` for `T = Any`, and storage of type `Matrix{T}` for an abstract integer `T`
  throws an `InexactError` on `Integer[0, 1]`, where the solve gives `0.5`. The base's `vcat` splat
  promoted both inputs to `Matrix{Float64}`. Each fix that guessed the type for one abstract `T`
  failed on the next one. Type the result only where `isconcretetype(T)`, keep the base path for
  every other `T`, and test `Any`, `Real` and `Integer` input, empty and not empty (T round 1a,
  verify 2 and the arbitrator's redesign, *a Runge–Kutta diagnostics plan*)
- **[TI-50]** **an inference query whose signature is wider than the argument type of a call:** from Julia
  1.14, the argument type of `Float64` in a call `f(Float64, s)` is `Core.TypeEgal{Float64}`, a
  strict subtype of `Type{Float64}`. `Base.return_types(f, (Type{T}, Int))` gave `Any` where a
  dependency's body lost the type, while `@inferred f(T, s)` passed, and only the 1.14 and nightly
  jobs of CI failed. Query with `(Core.Typeof(T), Int)`, and run a type assertion on the
  pre-release Julia too (T after verify 3, *a Runge–Kutta diagnostics plan*)
- **[TI-51]** **a dependency's constructor that builds a type parameter from a runtime value:** the solver
  package's `LevenbergMarquardt(T; μ₀)` ends in `Val(scaling)`, and its block-elimination problem
  carries a `Bool` type parameter, so a consumer's setup function that passes a caller's `μ₀`
  infers `LevenbergMarquardt{T, Val{_A}}`, and the solve's return infers `Any`, though every value
  is right and the base inferred concretely. Both critics passed it; the branch verifier found it
  after the PASS, at the cost of an arbitrator ruling. Run `Base.return_types` of each new entry
  point with the runtime arguments passed through a closure, before the critic, and route a loss
  that the dependency causes to its known issues with the measured cost (MSI1 after verify 3, *Port
  the solver consumers to the solver package*)
- **[TI-52]** a keyword guard written `x == DEFAULT || throw(ArgumentError(…))` on an untyped keyword: for
  `x = missing`, `==` returns `missing`, and `||` raises `TypeError: non-boolean (Missing) used in
  boolean context` in place of the guard's `ArgumentError`. Compare with `isequal`, and test
  `missing` and `nothing` beside the default and one other value (G round 1, both critics, *Port the
  solver consumers to the solver package*; the integrators' base package)
- **[TI-53]** **a garbage collection inside the measured step of an `@allocated` bound:** the bound passed
  locally and in every critic round, and failed in CI only, 2480 against 2048 B, because a
  collection fell inside the measured call. Measure with `GC.enable(false)` around the warm call,
  restored in a `finally`, and keep the bound (E1 after verify 3, *the coadjoint-orbit extension of
  a Vlasov solver package*)
- **[TI-54]** **an allocation ratio against a fresh-buffer step after moving an allocation into the buffer
  constructor:** moving a solver state of size `S` into the buffers makes a fresh-buffer step
  allocate `W + S + R`. A mutant that builds a solver inside the step allocates `b_shared = S + R`
  on shared buffers and `b_fresh = W + 2S + R` on fresh buffers, so `b_shared / b_fresh` stays
  below `1/2` whenever `W > R`, and the mutant survives `b_shared ≤ b_fresh ÷ 2`. Assert
  `b_shared ≤ b_buffers ÷ 2` beside it, where `b_buffers = W + S` is the allocation of building
  the buffers, so the mutant does not count `S` twice in the denominator (U round 1, *an audit of
  a Vlasov solver package*)
- **[TI-55]** **`merge` of a `NamedTuple` with a value of a small `Union` type:** calling
  `merge(work, (; solver))` widens the result to the abstract `NamedTuple` when `solver` has a
  two-element `Union` type, such as a solver from the solver package's `init`. Downstream steps
  then infer `Any` or `Tuple{Any, Any}` and add runtime dispatches in `run!`, while value tests
  pass. Build the tuple in a barrier helper `_with_solver(work, solver) = (; work..., solver)` so
  Julia union-splits the `Union` into concrete `NamedTuple` types, and pin `@inferred` on the step
  callers that build fresh buffers (U branch verifier after round 1 PASS, *an audit of a Vlasov
  solver package*)
- **[TI-56]** **a shared argument check tightened for one type:** a spec asked for a finite step cap in
  one method, and the branch put `isfinite` into the positivity check that three constructors share.
  Two other methods then refused `α_max = Inf`, a valid value that switches their cap off, and three
  critic rounds passed over it. List every caller of a shared check before you change it, put the
  stricter test into the one constructor that needs it, and test each other caller at the value that
  the change would refuse (G finish, after the verify 3 PASS, *Redesign the optimiser package*)
- **[TI-57]** **a change of a point detected by a proxy:** a solver decided that a manifold point had
  changed when its cached frame object was replaced, so an edit that left that object in place kept
  momentum of the old frame. Compare the point's data with a stored copy, leaf by leaf, refresh the
  copy after each accepted step, restore it on a rollback, and test an external edit per geometry
  (G verify 2, arbitrator, *Redesign the optimiser package*)
- **[TI-58]** **one leaf of a tree reset while other state stays shared:** an external edit of one leaf
  zeroed that leaf's moments, but the step counter of the bias correction is one integer for the
  tree. After 50 steps, the next step of that leaf was scaled by 0.709 in place of 1. Keep the counter
  per leaf, or state the shared counter in the docstring and test the value that follows from it
  (G verify 2, *Redesign the optimiser package*)
- **[TI-59]** **a host copy inside a device step:** `allowscalar(false)` permits a bulk `Array(x)`, the
  fields stay device arrays and the values agree, so a mutant that routes one array through the host
  survives all three checks. Bound the host allocation of the warm step at two sizes, where a copy
  grows with the size and the step does not (G verify 2, *Redesign the optimiser package*)
- **[TI-60]** **a printed object that does not evaluate:** `show` of a method printed its keywords in
  constructor form, but a field held a type with no `show` of its own, so the text named an internal
  parametric constructor and `eval(Meta.parse(...))` threw a `MethodError`. Where `show` promises
  constructor form, evaluate the printed text for each type that a field can hold (G round 1,
  *Redesign the optimiser package*)
- **[TI-61]** **a wrapper that fills defaults too early:** a composite integrator read the default solver
  and initial guess of each method that the caller gave, and passed them on as keywords. The inner
  constructor first replaces the method through a hook, `initmethod`, and then got the defaults of the
  old method as if the caller had chosen them. Forward only the values that the caller gives, with
  `missing` for the others. Test with a method whose hook returns a method with other defaults, and
  assert that those are in use: with equal defaults the test passes on the wrong code (B1 round 1,
  by the automated review and by neither critic, *a move of the splitting integrators*)
- **[TI-62]** **a cache in another element type than the problem's:** `Cache{ST}(problem, method)` takes any
  `ST`, because a solver asks for a cache of its dual numbers, but the inner constructor took its
  storage as an `AbstractArray{ST}` and got the initial condition of the problem. Every test used the
  problem's own type, and another `ST` raised a `MethodError`. Allocate with `similar(x, ST)`, and
  test each cache in every other precision (B1 round 2, by the automated review after the critic's
  PASS, *a move of the splitting integrators*)
- **[TI-63]** **an empty static array whose element type becomes `Union{}`:** `Adapt.adapt` rebuilds an
  `SArray` from the tuple of its converted entries, `SArray{S}(ntuple(…))`. An empty tuple carries no
  element type, so the result has `Union{}`, and `Union{} <: Complex` is true. A guard on
  `eltype(x) <: Complex` then refused a real mass matrix as complex, with an `ArgumentError`. Test
  the entries, `any(w -> w isa Complex, x)`, and run the guard on an empty static input (G5 round 1,
  by both critics, *the solver package*)
- **[TI-64]** **a generated problem without a field that one option reads:** the outer problem of an in-place
  block elimination has no field `J`, and the measured slope of a reused factor reads it, so that
  option raised a `FieldError`. The default options never read the field, and their tests passed.
  Run each option that reads the problem on each problem type that a wrapper generates (G1, in the
  review of its pull request, *the solver package*)
