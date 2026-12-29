#!/usr/bin/env julia
#
# Checks for hostile.jl. Run after any change to it, with the default Julia:
#
#   julia --startup-file=no hostile-test.jl
#
# Each fixture is a small package that uses the standard library (and an offline stub ForwardDiff
# package for the Dual cases), in a git repository under tempdir() with a base commit and a head
# commit; the script runs on it in a process of its own, and runs each side in a process of its
# own. The script keeps its run directories under ~/Research/.scratch/hostile/; the tests remove
# the ones they make.

using Test, UUIDs

# Run as a script, the file runs again inside one test set, so that it prints one summary table.
if abspath(PROGRAM_FILE) == @__FILE__() && Test.get_testset_depth() == 0
    @testset "hostile-test.jl" verbose = true include(@__FILE__)
    exit()
end

module Hostile
include(joinpath(@__DIR__, "hostile.jl"))
end

const SCRIPT = joinpath(@__DIR__, "hostile.jl")
const RUNS_DIR = expanduser("~/Research/.scratch/hostile")
const ROOT = mktempdir()
const MADE = String[]
const GITENV = filter(((k, _),) -> !startswith(k, "GIT_"), ENV)

git(dir, args...) =
    run(setenv(`git -c user.name=fixture -c user.email=fixture@example.org $args`, GITENV; dir))
git_read(dir, args...) = read(setenv(`git $args`, GITENV; dir), String)

"Write each `path => text` under `dir`."
function files!(dir, files)
    for (p, t) in files
        f = joinpath(dir, p)
        mkpath(dirname(f))
        write(f, t)
    end
end

"Minimal offline ForwardDiff stub package under `ROOT` with a `Dual{T, V, N} <: Real` type."
function make_forwarddiff_stub()
    dir = mkpath(joinpath(ROOT, "ForwardDiff"))
    uuid = string(uuid5(UUID("7b4e9c1a-3d2f-4e8a-9b1c-5d6e7f8a9b0c"), "ForwardDiffStub"))
    files!(
        dir,
        [
            "Project.toml" => """
                name = "ForwardDiff"
                uuid = "$uuid"
                version = "0.1.0"
                """,
            "src/ForwardDiff.jl" => """
                module ForwardDiff

                export Dual, value, partials

                struct Dual{T, V <: Real, N} <: Real
                    val::V
                    part::NTuple{N, V}
                end

                Dual{T, V, N}(x::Real) where {T, V <: Real, N} =
                    Dual{T, V, N}(V(x), ntuple(_ -> zero(V), Val(N)))
                Dual{T, V, N}(x::Real, p::Real) where {T, V <: Real, N} =
                    Dual{T, V, N}(V(x), ntuple(_ -> V(p), Val(N)))

                value(d::Dual) = d.val
                partials(d::Dual) = d.part

                Base.isfinite(d::Dual) = isfinite(d.val) && all(isfinite, d.part)
                Base.isnan(d::Dual) = isnan(d.val) || any(isnan, d.part)
                Base.isinf(d::Dual) = isinf(d.val) || any(isinf, d.part)
                Base.zero(::Type{Dual{T, V, N}}) where {T, V, N} = Dual{T, V, N}(zero(V))
                Base.one(::Type{Dual{T, V, N}}) where {T, V, N} = Dual{T, V, N}(one(V))
                Base.eps(::Type{Dual{T, V, N}}) where {T, V, N} = eps(V)
                Base.float(::Type{Dual{T, V, N}}) where {T, V, N} = Dual{T, float(V), N}
                Base.abs(d::Dual{T, V, N}) where {T, V, N} =
                    Dual{T, V, N}(abs(d.val), d.val < 0 ? map(-, d.part) : d.part)
                Base.:+(a::Dual{T, V, N}, b::Dual{T, V, N}) where {T, V, N} =
                    Dual{T, V, N}(a.val + b.val, map(+, a.part, b.part))
                Base.:-(a::Dual{T, V, N}, b::Dual{T, V, N}) where {T, V, N} =
                    Dual{T, V, N}(a.val - b.val, map(-, a.part, b.part))
                Base.:-(a::Dual{T, V, N}) where {T, V, N} =
                    Dual{T, V, N}(-a.val, map(-, a.part))
                Base.:*(a::Dual{T, V, N}, b::Dual{T, V, N}) where {T, V, N} =
                    Dual{T, V, N}(a.val * b.val, ntuple(i -> a.val * b.part[i] + b.val * a.part[i], Val(N)))
                Base.:*(c::Real, a::Dual{T, V, N}) where {T, V, N} =
                    Dual{T, V, N}(V(c) * a.val, map(p -> V(c) * p, a.part))
                Base.:*(a::Dual{T, V, N}, c::Real) where {T, V, N} = c * a
                Base.:/(a::Dual{T, V, N}, c::Real) where {T, V, N} =
                    Dual{T, V, N}(a.val / V(c), map(p -> p / V(c), a.part))
                Base.:+(a::Dual{T, V, N}, c::Real) where {T, V, N} =
                    Dual{T, V, N}(a.val + V(c), a.part)
                Base.:+(c::Real, a::Dual{T, V, N}) where {T, V, N} = a + c
                Base.promote_rule(::Type{Dual{T, V, N}}, ::Type{S}) where {T, V, N, S <: Real} =
                    Dual{T, promote_type(V, S), N}
                Base.convert(::Type{Dual{T, V, N}}, x::Real) where {T, V, N} = Dual{T, V, N}(x)
                Base.convert(::Type{Dual{T, V, N}}, d::Dual{T, V, N}) where {T, V, N} = d
                Base.:(==)(a::Dual, b::Dual) = a.val == b.val && a.part == b.part
                Base.isless(a::Dual, b::Dual) = isless(a.val, b.val)

                end
                """,
        ],
    )
    return (; dir, uuid)
end

const FD_STUB = make_forwarddiff_stub()

"Test environment files wiring the offline ForwardDiff stub into `test/Project.toml`."
function forwarddiff_test_files()
    p = repr(FD_STUB.dir)
    return [
        "test/Project.toml" => """
            [deps]
            ForwardDiff = "$(FD_STUB.uuid)"

            [sources]
            ForwardDiff = { path = $p }
            """,
        "test/Manifest.toml" => """
            julia_version = "$VERSION"
            manifest_format = "2.0"

            [[deps.ForwardDiff]]
            path = $p
            uuid = "$(FD_STUB.uuid)"
            version = "0.1.0"
            """,
    ]
end

"""
A package `name` in a new git repository under `ROOT`: a base commit with `base` and a head commit
with `head` on top. With `with_forwarddiff = true`, the fixture's test environment includes the
offline ForwardDiff stub.
"""
function fixture(name, base, head; project = "", headproject = project, with_forwarddiff = false)
    dir = mkpath(joinpath(ROOT, name))
    proj(extra) =
        "name = \"$name\"\nuuid = \"$(uuid5(UUID("8a4d2c6e-1f3b-4a5c-9d7e-0f1a2b3c4d5e"), name))\"\nversion = \"0.1.0\"\n$extra"
    fd_files = with_forwarddiff ? forwarddiff_test_files() : Pair{String, String}[]
    git(dir, "init", "-q", ".")
    files!(dir, ["Project.toml" => proj(project), ".gitignore" => "Manifest.toml\n", fd_files..., base...])
    git(dir, "add", "--all")
    git(dir, "commit", "-q", "-m", "base")
    files!(dir, ["Project.toml" => proj(headproject), head...])
    git(dir, "add", "--all")
    git(dir, "commit", "-q", "--allow-empty", "-m", "head")
    return dir
end

"Write a cases file under `ROOT/cases/` and return its path."
function write_cases(stem, body)
    p = joinpath(ROOT, "cases", "$stem.jl")
    mkpath(dirname(p))
    write(p, body)
    return p
end

"""
Run `hostile.jl` with `args`, from `dir`, with `--color=no`; return exit code, signal, stdout,
stderr, and the run directory path.
"""
function run_hostile(args...; dir = ROOT, env = ())
    out, err = IOBuffer(), IOBuffer()
    cmd = addenv(Cmd(`$(Base.julia_cmd()) --startup-file=no --color=no $SCRIPT $args`; dir), env...)
    p = run(pipeline(ignorestatus(cmd); stdout = out, stderr = err))
    o = String(take!(out))
    m = match(r"run directory (\S+)", o)
    rundir = m === nothing ? "" : String(m[1])
    isempty(rundir) || push!(MADE, rundir)
    return (; code = p.exitcode, signal = p.termsignal, out = o, err = String(take!(err)), run = rundir)
end

lines(out, prefix) = [String(l) for l in split(out, '\n') if startswith(l, prefix)]
verdict(out) = only(lines(out, "Verdict: "))
mod(name, body) = "module $name\n$body\nend\n"

@testset "invalid arguments and case definitions exit 2" begin
    repo = fixture("HArgs", ["src/HArgs.jl" => mod("HArgs", "f(x) = x")], [])
    good_cases = write_cases(
        "good_args",
        """
        [
            (name = "id", args = (T, s) -> (T(s),), call = (x,) -> HArgs.f(x), range = (1e-2, 1e2)),
        ]
        """,
    )
    nogit = mkpath(joinpath(ROOT, "nogit"))
    write(joinpath(nogit, "Project.toml"), "name = \"HNoGit\"\n")
    noproject = mkpath(joinpath(ROOT, "noproject"))
    git(noproject, "init", "-q", ".")
    noname = mkpath(joinpath(ROOT, "noname"))
    git(noname, "init", "-q", ".")
    write(joinpath(noname, "Project.toml"), "version = \"0.1.0\"\n")

    runs() = isdir(RUNS_DIR) ? filter(d -> startswith(d, "HArgs-") || startswith(d, "HNoGit-"), readdir(RUNS_DIR)) : String[]
    before = runs()

    for (args, needle) in [
        (String[], "<package>"),
        ([repo], "<base>"),
        ([repo, "HEAD"], "<cases.jl>"),
        ([repo, "HEAD", good_cases, "extra"], "not"),
        ([repo, "HEAD", good_cases, "--bogus"], "unknown option --bogus"),
        ([repo, "HEAD", good_cases, "--timeout", "0"], "--timeout"),
        ([repo, "HEAD", good_cases, "--timeout", "-5"], "--timeout"),
        ([repo, "HEAD", good_cases, "--timeout", "NaN"], "--timeout"),
        ([repo, "HEAD", good_cases, "--timeout", "Inf"], "--timeout"),
        ([repo, "HEAD", good_cases, "--timeout", "-Inf"], "--timeout"),
        ([repo, "HEAD", good_cases, "--timeout", "abc"], "--timeout"),
        ([repo, "HEAD", good_cases, "--timeout"], "--timeout"),
        ([repo, "-f", good_cases], "-f"),
        ([repo, "", good_cases], "<base> is empty"),
        ([repo, "no-such-ref", good_cases], "no-such-ref"),
        ([joinpath(ROOT, "missing_pkg"), "HEAD", good_cases], "not a directory"),
        ([nogit, "HEAD", good_cases], "not a git repository"),
        ([noproject, "HEAD", good_cases], "has no Project.toml"),
        ([noname, "HEAD", good_cases], "Project.toml has no name"),
        ([repo, "HEAD", joinpath(ROOT, "no_such_cases.jl")], "does not exist"),
    ]
        r = run_hostile(args...)
        @test r.code == 2
        @test r.signal == 0
        @test occursin(needle, r.err)
        @test isempty(r.run)
    end
    @test runs() == before

    # validate_base refuses a leading dash directly before running git
    @test startswith(Hostile.validate_base(repo, "-f"), "<base> must not start with '-'")
    @test startswith(Hostile.validate_base(repo, "--exec=echo"), "<base> must not start with '-'")
    @test Hostile.validate_base(repo, "HEAD") === nothing

    # Valid CLI argument parsing
    a = Hostile.arguments([repo, "HEAD", good_cases])
    @test a isa NamedTuple && a.timeout == 600.0
    a2 = Hostile.arguments([repo, "HEAD", good_cases, "--timeout", "12.5"])
    @test a2 isa NamedTuple && a2.timeout == 12.5

    # Unit checks for validate_cases
    ok_args = (T, s) -> (T(s),)
    ok_call = (x,) -> x
    @test Hostile.validate_cases(nothing) isa String
    @test Hostile.validate_cases((name = "a", args = ok_args, call = ok_call, range = (1.0, 2.0))) isa String
    @test Hostile.validate_cases(["not a namedtuple"]) isa String
    @test Hostile.validate_cases([(args = ok_args, call = ok_call, range = (1.0, 2.0))]) isa String
    @test Hostile.validate_cases([(name = "a", call = ok_call, range = (1.0, 2.0))]) isa String
    @test Hostile.validate_cases([(name = "a", args = ok_args, range = (1.0, 2.0))]) isa String
    @test Hostile.validate_cases([(name = "a", args = ok_args, call = ok_call)]) isa String
    @test Hostile.validate_cases([(name = "a", args = ok_args, call = ok_call, range = (1.0, 2.0), extra = 1)]) isa String
    @test Hostile.validate_cases([(name = "", args = ok_args, call = ok_call, range = (1.0, 2.0))]) isa String
    @test Hostile.validate_cases([(name = "   ", args = ok_args, call = ok_call, range = (1.0, 2.0))]) isa String
    @test Hostile.validate_cases([
        (name = "dup", args = ok_args, call = ok_call, range = (1.0, 2.0)),
        (name = "dup", args = ok_args, call = ok_call, range = (1.0, 2.0)),
    ]) isa String
    @test Hostile.validate_cases([(name = "a", args = 1, call = ok_call, range = (1.0, 2.0))]) isa String
    @test Hostile.validate_cases([(name = "a", args = ok_args, call = 1, range = (1.0, 2.0))]) isa String
    for bad_range in [(0.0, 1.0), (-1.0, 1.0), (10.0, 1.0), (NaN, 1.0), (1.0, Inf), (-Inf, 1.0), (true, true), (1.0,)]
        @test Hostile.validate_cases([(name = "a", args = ok_args, call = ok_call, range = bad_range)]) isa String
    end
    # omit with unknown tag, empty reason, blank reason, or wrong container
    for bad_omit in [
        Dict(:Float16 => "not supported"),
        Dict(:Int => ""),
        Dict(:Int => "   \t "),
        Dict(:Int => 42),
        (Int = "",),
        [:Int],
    ]
        @test Hostile.validate_cases([(name = "a", args = ok_args, call = ok_call, range = (1.0, 2.0), omit = bad_omit)]) isa String
    end

    # End-to-end subprocess tests for malformed cases exiting 2 with stderr diagnostic
    for (stem, body, needle) in [
        (
            "bad_range",
            "[(name = \"r\", args = (T, s) -> (T(s),), call = (x,) -> HArgs.f(x), range = (0.0, 10.0))]",
            "range",
        ),
        (
            "reversed_range",
            "[(name = \"r\", args = (T, s) -> (T(s),), call = (x,) -> HArgs.f(x), range = (10.0, 1.0))]",
            "range",
        ),
        (
            "blank_omit",
            "[(name = \"o\", args = (T, s) -> (T(s),), call = (x,) -> HArgs.f(x), range = (1.0, 10.0), omit = Dict(:Int => \"   \"))]",
            "omit",
        ),
        (
            "empty_omit",
            "[(name = \"o\", args = (T, s) -> (T(s),), call = (x,) -> HArgs.f(x), range = (1.0, 10.0), omit = Dict(:Int => \"\"))]",
            "omit",
        ),
        (
            "unknown_omit_tag",
            "[(name = \"o\", args = (T, s) -> (T(s),), call = (x,) -> HArgs.f(x), range = (1.0, 10.0), omit = Dict(:Float16 => \"reason\"))]",
            "omit",
        ),
        (
            "dup_name",
            """
            [
                (name = "same", args = (T, s) -> (T(s),), call = (x,) -> HArgs.f(x), range = (1.0, 10.0)),
                (name = "same", args = (T, s) -> (T(s),), call = (x,) -> HArgs.f(x), range = (1.0, 10.0)),
            ]
            """,
            "duplicate",
        ),
    ]
        cf = write_cases(stem, body)
        r = run_hostile(repo, "HEAD~1", cf)
        @test r.code == 2
        @test r.signal == 0
        @test occursin(needle, r.err)
    end
end

@testset "scales stay inside the stated range" begin
    @test Hostile.scales_for_range(1e-4, 1e4) == [1e-4, 1.0, 1e4]
    @test Hostile.scales_for_range(10.0, 1e4) == [10.0, 1e4]
    @test Hostile.scales_for_range(1e-4, 0.5) == [1e-4, 0.5]
    @test Hostile.scales_for_range(1.0, 1e4) == [1.0, 1e4]
    @test Hostile.scales_for_range(1e-4, 1.0) == [1e-4, 1.0]
    @test Hostile.scales_for_range(1.0, 1.0) == [1.0]
    @test Hostile.scales_for_range(5.0, 5.0) == [5.0]

    # End-to-end: head throws if scale < 10.0 reaches the (10.0, 1e4) case
    pkg = fixture(
        "HScales",
        ["src/HScales.jl" => mod("HScales", """
            f(x) = x
            above_ten(x) = x
            """)],
        ["src/HScales.jl" => mod("HScales", """
            f(x) = x
            above_ten(x) = x < 10 ? error("scale below 10 reached: \$x") : x
            """)],
    )
    cf = write_cases(
        "scales_cases",
        """
        [
            (
                name = "spans_one",
                args = (T, s) -> (T === Int ? round(Int, max(1.0, s)) : T(s),),
                call = (x,) -> HScales.f(x),
                range = (1e-4, 1e4),
            ),
            (
                name = "above_one",
                args = (T, s) -> (T === Int ? round(Int, s) : T(s),),
                call = (x,) -> HScales.above_ten(x),
                range = (10.0, 1e4),
            ),
        ]
        """,
    )
    r = run_hostile(pkg, "HEAD~1", cf)
    @test r.code == 0
    @test r.signal == 0
    @test isempty(lines(r.out, "FAIL:"))
    @test startswith(verdict(r.out), "Verdict: PASS — 0 FAIL, 0 UNKNOWN, ")
    hj = Hostile.JSON.parsefile(joinpath(r.run, "head.json"))
    by_case = Dict(c["name"] => c["scales"] for c in hj["cases"])
    @test by_case["spans_one"] == [1e-4, 1.0, 1e4]
    @test by_case["above_one"] == [10.0, 1e4]
    above_scales = unique([res["scale"] for res in hj["results"] if res["case"] == "above_one"])
    @test all(s -> 10.0 <= s <= 1e4, above_scales)
    @test !(1.0 in above_scales)
end

@testset "a non-finite result from finite input fails" begin
    pkg = fixture(
        "HNonFinite",
        ["src/HNonFinite.jl" => mod("HNonFinite", """
            f_nan(x) = x
            f_inf(x) = x
            f_arr(x) = [x, x]
            f_tup(x) = (x, x)
            """)],
        ["src/HNonFinite.jl" => mod("HNonFinite", """
            f_nan(x) = x / zero(x) - x / zero(x)
            f_inf(x) = one(x) / zero(x)
            f_arr(x) = [x, x / zero(x) - x / zero(x)]
            f_tup(x) = (x, one(x) / zero(x))
            """)],
    )
    cf = write_cases(
        "nonfinite_cases",
        """
        [
            (name = "nan_scalar", args = (T, s) -> (T(s),), call = (x,) -> HNonFinite.f_nan(x), range = (1.0, 4.0), omit = Dict(:Int => "float test")),
            (name = "inf_scalar", args = (T, s) -> (T(s),), call = (x,) -> HNonFinite.f_inf(x), range = (1.0, 4.0), omit = Dict(:Int => "float test")),
            (name = "nan_array", args = (T, s) -> (T(s),), call = (x,) -> HNonFinite.f_arr(x), range = (1.0, 4.0), omit = Dict(:Int => "float test")),
            (name = "inf_tuple", args = (T, s) -> (T(s),), call = (x,) -> HNonFinite.f_tup(x), range = (1.0, 4.0), omit = Dict(:Int => "float test")),
        ]
        """,
    )
    r = run_hostile(pkg, "HEAD~1", cf)
    @test r.code == 1
    @test r.signal == 0
    @test startswith(verdict(r.out), "Verdict: FAIL — ")
    fails = lines(r.out, "FAIL: non-finite result: ")
    @test any(l -> occursin("nan_scalar [T=Float64, scale=1.0]", l), fails)
    @test any(l -> occursin("inf_scalar [T=Float32, scale=4.0]", l), fails)
    @test any(l -> occursin("nan_array [T=BigFloat, scale=1.0]", l), fails)
    @test any(l -> occursin("inf_tuple [T=Float64, scale=4.0]", l), fails)

    # A non-finite input (e.g. Float32 overflow of a Float64 range endpoint) must not trigger FAIL
    pkg_ovf = fixture("HOverflowInput", ["src/HOverflowInput.jl" => mod("HOverflowInput", "id(x) = x")], [])
    cf_ovf = write_cases(
        "overflow_input_cases",
        """
        [
            (name = "huge_scale", args = (T, s) -> (T(s),), call = (x,) -> HOverflowInput.id(x), range = (1.0, 1e100), omit = Dict(:Int => "exceeds Int")),
        ]
        """,
    )
    r_ovf = run_hostile(pkg_ovf, "HEAD~1", cf_ovf)
    @test r_ovf.code == 0
    @test isempty(lines(r_ovf.out, "FAIL: non-finite result:"))
end

@testset "a wrong element type fails" begin
    pkg_bad = fixture(
        "HBadEltype",
        ["src/HBadEltype.jl" => mod("HBadEltype", """
            keep_f32(x) = x
            keep_arr(x) = [x]
            keep_nt(x) = (ok = true, val = x)
            keep_dual(x) = x
            """)],
        ["src/HBadEltype.jl" => mod("HBadEltype", """
            keep_f32(x::Float32) = Float64(x)
            keep_f32(x) = x
            keep_arr(x::Float32) = Float64[Float64(x)]
            keep_arr(x) = [x]
            keep_nt(x::BigFloat) = (ok = true, val = Float64(x))
            keep_nt(x) = (ok = true, val = x)
            keep_dual(x) = x isa Real && !(x isa Union{Float32, Float64, BigFloat, Int}) ? Float64(x.val) : x
            """)];
        with_forwarddiff = true,
    )
    cf_bad = write_cases(
        "bad_eltype_cases",
        """
        [
            (name = "widen_f32", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HBadEltype.keep_f32(x), range = (1.0, 2.0)),
            (name = "widen_arr", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HBadEltype.keep_arr(x), range = (1.0, 2.0)),
            (name = "narrow_big", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HBadEltype.keep_nt(x), range = (1.0, 2.0)),
            (name = "drop_dual", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HBadEltype.keep_dual(x), range = (1.0, 2.0)),
        ]
        """,
    )
    r_bad = run_hostile(pkg_bad, "HEAD~1", cf_bad)
    @test r_bad.code == 1
    @test r_bad.signal == 0
    @test startswith(verdict(r_bad.out), "Verdict: FAIL — ")
    fails = lines(r_bad.out, "FAIL: wrong element type: ")
    @test any(l -> occursin("widen_f32 [T=Float32, scale=1.0]: got Float64, expected Float32", l), fails)
    @test any(l -> occursin("widen_arr [T=Float32, scale=1.0]: got Float64, expected Float32", l), fails)
    @test any(l -> occursin("narrow_big [T=BigFloat, scale=1.0]: got Float64, expected BigFloat", l), fails)
    @test any(l -> occursin("drop_dual [T=Dual, scale=1.0]: got Float64, expected ForwardDiff.Dual", l), fails)

    # Bool, AbstractArray{Bool}, Complex{T}, and Int -> Float64 must pass
    pkg_ok = fixture(
        "HBoolExempt",
        ["src/HBoolExempt.jl" => mod("HBoolExempt", """
            is_pos(x) = x > zero(x)
            mask(x) = Bool[x > zero(x), isfinite(x)]
            bit_mask(x) = BitVector([x > zero(x), isfinite(x)])
            with_flag(x) = (x, x > zero(x))
            as_complex(x) = Complex(x, zero(x))
            as_float(x::Int) = Float64(x)
            as_float(x) = x
            """)],
        [];
        with_forwarddiff = true,
    )
    cf_ok = write_cases(
        "bool_exempt_cases",
        """
        [
            (name = "bool_scalar", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HBoolExempt.is_pos(x), range = (1.0, 2.0)),
            (name = "bool_array", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HBoolExempt.mask(x), range = (1.0, 2.0)),
            (name = "bit_vector", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HBoolExempt.bit_mask(x), range = (1.0, 2.0)),
            (name = "tuple_with_bool", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HBoolExempt.with_flag(x), range = (1.0, 2.0)),
            (name = "complex_ok", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HBoolExempt.as_complex(x), range = (1.0, 2.0), omit = Dict(:Dual => "Real only")),
            (name = "int_to_float", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HBoolExempt.as_float(x), range = (1.0, 2.0)),
        ]
        """,
    )
    r_ok = run_hostile(pkg_ok, "HEAD~1", cf_ok)
    @test r_ok.code == 0
    @test r_ok.signal == 0
    @test isempty(lines(r_ok.out, "FAIL:"))
    @test startswith(verdict(r_ok.out), "Verdict: PASS — 0 FAIL, 0 UNKNOWN, ")
end

@testset "head throwing where base returned fails" begin
    pkg = fixture(
        "HThrowReg",
        ["src/HThrowReg.jl" => mod("HThrowReg", "compute(x) = x + one(x)")],
        ["src/HThrowReg.jl" => mod("HThrowReg", "compute(x) = throw(DomainError(x, \"head regression\"))")],
    )
    cf = write_cases(
        "throw_reg_cases",
        """
        [
            (name = "compute", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HThrowReg.compute(x), range = (1.0, 4.0)),
        ]
        """,
    )
    r = run_hostile(pkg, "HEAD~1", cf)
    @test r.code == 1
    @test r.signal == 0
    @test startswith(verdict(r.out), "Verdict: FAIL — ")
    fails = lines(r.out, "FAIL: head threw where base returned: ")
    @test any(l -> occursin("compute [T=Float64, scale=1.0]", l) && occursin("head regression", l), fails)
    @test any(l -> occursin("compute [T=Int, scale=4.0]", l), fails)
end

@testset "other base-head differences are information" begin
    pkg = fixture(
        "HInfoDiff",
        ["src/HInfoDiff.jl" => mod("HInfoDiff", """
            shifted(x) = x
            tiny_ulp(x) = x
            fixed_err(x) = throw(ArgumentError("base failed"))
            both_err(x) = throw(ArgumentError("shared failure"))
            type_diff(x::Int) = x
            type_diff(x) = x
            """)],
        ["src/HInfoDiff.jl" => mod("HInfoDiff", """
            shifted(x) = x + one(x)
            tiny_ulp(x::AbstractFloat) = x + 2 * eps(typeof(x)) * max(one(x), abs(x))
            tiny_ulp(x) = x
            fixed_err(x) = x + one(x)
            both_err(x) = throw(DomainError(x, "still fails"))
            type_diff(x::Int) = Float64(x)
            type_diff(x) = x
            """)],
    )
    cf = write_cases(
        "info_diff_cases",
        """
        [
            (name = "shifted", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HInfoDiff.shifted(x), range = (1.0, 2.0)),
            (name = "tiny_ulp", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HInfoDiff.tiny_ulp(x), range = (1.0, 2.0)),
            (name = "fixed_err", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HInfoDiff.fixed_err(x), range = (1.0, 2.0)),
            (name = "both_err", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HInfoDiff.both_err(x), range = (1.0, 2.0)),
            (name = "type_diff", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HInfoDiff.type_diff(x), range = (1.0, 2.0), omit = Dict(:BigFloat => "skip big")),
        ]
        """,
    )
    r = run_hostile(pkg, "HEAD~1", cf)
    @test r.code == 0
    @test r.signal == 0
    @test isempty(lines(r.out, "FAIL:"))
    @test isempty(lines(r.out, "UNKNOWN:"))
    @test startswith(verdict(r.out), "Verdict: PASS — 0 FAIL, 0 UNKNOWN, ")
    infos = lines(r.out, "INFO: ")
    @test any(l -> occursin("shifted [T=Float64, scale=1.0]", l), infos)
    @test !any(l -> occursin("tiny_ulp", l), infos)
    @test any(l -> occursin("base threw where head returned: fixed_err [T=Float64, scale=1.0]", l), infos)
    @test any(l -> occursin("both sides threw: both_err [T=Float64, scale=1.0]", l), infos)
    @test any(l -> occursin("concrete type changed: type_diff [T=Int, scale=1.0]", l), infos)
    @test any(l -> occursin("omitted: type_diff [T=BigFloat]: skip big", l), infos)
end

@testset "ForwardDiff dual numbers run when available and skip cleanly when absent" begin
    # With ForwardDiff present: Dual executes
    pkg_with = fixture(
        "HDualWith",
        ["src/HDualWith.jl" => mod("HDualWith", "sq(x) = x * x + x")],
        [];
        with_forwarddiff = true,
    )
    cf_with = write_cases(
        "dual_with_cases",
        """
        [
            (name = "sq", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HDualWith.sq(x), range = (1.0, 3.0)),
        ]
        """,
    )
    r_with = run_hostile(pkg_with, "HEAD~1", cf_with)
    @test r_with.code == 0
    @test r_with.signal == 0
    @test isempty(lines(r_with.out, "FAIL:"))
    @test isempty(lines(r_with.out, "UNKNOWN:"))
    @test startswith(verdict(r_with.out), "Verdict: PASS — 0 FAIL, 0 UNKNOWN, ")
    hj = Hostile.JSON.parsefile(joinpath(r_with.run, "head.json"))
    bj = Hostile.JSON.parsefile(joinpath(r_with.run, "base.json"))
    @test hj["forwarddiff"] === true && bj["forwarddiff"] === true
    dual_rows = filter(row -> row["type"] == "Dual", hj["results"])
    @test length(dual_rows) == 2
    @test all(row -> row["status"] == "ok" && row["bad_eltype"] === nothing, dual_rows)

    # A defect that triggers only on Dual must be caught
    pkg_dual_bug = fixture(
        "HDualBug",
        ["src/HDualBug.jl" => mod("HDualBug", "g(x) = x")],
        ["src/HDualBug.jl" => mod("HDualBug", "g(x) = x isa Real && !(x isa Union{Float32, Float64, BigFloat, Int}) ? typeof(x)(NaN, 0.0) : x")];
        with_forwarddiff = true,
    )
    cf_bug = write_cases(
        "dual_bug_cases",
        """
        [
            (name = "dual_nan", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HDualBug.g(x), range = (1.0, 2.0)),
        ]
        """,
    )
    r_bug = run_hostile(pkg_dual_bug, "HEAD~1", cf_bug)
    @test r_bug.code == 1
    @test any(l -> occursin("dual_nan [T=Dual, scale=1.0]", l), lines(r_bug.out, "FAIL: non-finite result: "))

    # Without ForwardDiff: skips :Dual with INFO and exits 0
    pkg_without = fixture(
        "HDualWithout",
        ["src/HDualWithout.jl" => mod("HDualWithout", "sq(x) = x * x")],
        [];
        with_forwarddiff = false,
    )
    cf_without = write_cases(
        "dual_without_cases",
        """
        [
            (name = "sq", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HDualWithout.sq(x), range = (1.0, 3.0)),
        ]
        """,
    )
    r_without = run_hostile(pkg_without, "HEAD~1", cf_without)
    @test r_without.code == 0
    @test r_without.signal == 0
    @test isempty(lines(r_without.out, "FAIL:"))
    @test isempty(lines(r_without.out, "UNKNOWN:"))
    @test startswith(verdict(r_without.out), "Verdict: PASS — 0 FAIL, 0 UNKNOWN, ")
    @test any(l -> occursin("ForwardDiff", l) && occursin(":Dual", l), lines(r_without.out, "INFO: "))
end

@testset "head load failure fails, base load failure and timeout are UNKNOWN" begin
    # Head fails to load -> FAIL, exit 1
    pkg_hload = fixture(
        "HHeadFail",
        ["src/HHeadFail.jl" => mod("HHeadFail", "f(x) = x")],
        ["src/HHeadFail.jl" => mod("HHeadFail", "error(\"broken head load\")")],
    )
    cf_hload = write_cases("hload_cases", "[(name = \"f\", args = (T, s) -> (T(s),), call = (x,) -> HHeadFail.f(x), range = (1.0, 2.0))]")
    r_hload = run_hostile(pkg_hload, "HEAD~1", cf_hload)
    @test r_hload.code == 1
    @test any(l -> occursin("broken head load", l), lines(r_hload.out, "FAIL: the head does not load: "))
    @test startswith(verdict(r_hload.out), "Verdict: FAIL — ")

    # Base fails to load -> UNKNOWN, exit 3
    pkg_bload = fixture(
        "HBaseFail",
        ["src/HBaseFail.jl" => mod("HBaseFail", "error(\"broken base load\")")],
        ["src/HBaseFail.jl" => mod("HBaseFail", "f(x) = x")],
    )
    cf_bload = write_cases("bload_cases", "[(name = \"f\", args = (T, s) -> (T(s),), call = (x,) -> HBaseFail.f(x), range = (1.0, 2.0))]")
    r_bload = run_hostile(pkg_bload, "HEAD~1", cf_bload)
    @test r_bload.code == 3
    @test any(l -> occursin("broken base load", l), lines(r_bload.out, "UNKNOWN: the base does not load: "))
    @test startswith(verdict(r_bload.out), "Verdict: UNKNOWN — 0 FAIL, ")

    # Timeout -> UNKNOWN, exit 3
    pkg_to = fixture(
        "HTimeout",
        ["src/HTimeout.jl" => mod("HTimeout", "slow(x) = (sleep(30); x)")],
        [],
    )
    cf_to = write_cases("timeout_cases", "[(name = \"slow\", args = (T, s) -> (T(s),), call = (x,) -> HTimeout.slow(x), range = (1.0, 2.0))]")
    r_to = run_hostile(pkg_to, "HEAD~1", cf_to, "--timeout", "2")
    @test r_to.code == 3
    @test !isempty(lines(r_to.out, "UNKNOWN: "))
    @test any(l -> occursin("timed out", l), lines(r_to.out, "UNKNOWN: "))
    @test startswith(verdict(r_to.out), "Verdict: UNKNOWN — 0 FAIL, ")
end

@testset "cases.jl supports include and @eval and leaves the tree clean" begin
    pkg = fixture("HMod", ["src/HMod.jl" => mod("HMod", "f(x) = x + one(x)")], [])
    status_before = git_read(pkg, "status", "--porcelain", "--ignored")
    helper = write_cases("helper_mod", "make_arg(T, s) = (T === Int ? round(Int, s) : T(s),)\n")
    cf = write_cases(
        "eval_include_cases",
        """
        include($(repr(helper)))
        @eval const CASE_RANGE = (1.0, 2.0)
        [
            (name = "with_helper", args = make_arg, call = (x,) -> HMod.f(x), range = CASE_RANGE),
        ]
        """,
    )
    r = run_hostile(pkg, "HEAD~1", cf)
    @test r.code == 0
    @test isempty(lines(r.out, "FAIL:"))
    @test git_read(pkg, "status", "--porcelain", "--ignored") == status_before
    @test !any(startswith("HMod-base-"), readdir(r.run))
    @test !any(startswith("HMod-head"), readdir(r.run))
end

@testset "unit checks for comparison, finiteness, eltype, and exception unwrapping" begin
    # Unwrapping nested LoadError around InterruptException
    nested = LoadError("a.jl", 1, LoadError("b.jl", 2, InterruptException()))
    @test Hostile.unwrap_exception(nested) isa InterruptException
    @test Hostile.unwrap_exception(ArgumentError("x")) isa ArgumentError

    # 8-ULP tolerance boundary and overflow-safe BigFloat comparison
    enc(x) = Hostile.encode_value(x, nothing)
    eps64 = BigFloat(eps(Float64))
    @test Hostile.values_close(enc(1.0), enc(1.0 + 7 * eps(Float64)), eps64)[1] === :same
    @test Hostile.values_close(enc(1.0), enc(1.0 + 10 * eps(Float64)), eps64)[1] === :value_diff
    @test Hostile.values_close(enc(1e308), enc(-1e308), eps64)[1] === :value_diff
    @test Hostile.values_close(enc(1), enc(1), eps64)[1] === :same
    @test Hostile.values_close(enc(1), enc(2), eps64)[1] === :value_diff
    @test Hostile.values_close(enc(1), enc(1.0), eps64)[1] === :type_diff
    @test Hostile.values_close(enc(Complex(1.0, 2.0)), enc(Complex(1.0 + 2 * eps(Float64), 2.0)), eps64)[1] === :same
    @test Hostile.values_close(enc(Complex(1.0, 2.0)), enc(Complex(1.5, 2.0)), eps64)[1] === :value_diff
    @test Hostile.values_close(enc([1.0, 2.0]), enc([1.0, 2.0]), eps64)[1] === :same
    @test Hostile.values_close(enc([1.0, 2.0]), enc([1.0, 3.0]), eps64)[1] === :value_diff
    @test Hostile.values_close(enc((a = 1.0,)), enc((a = 2.0,)), eps64)[1] === :value_diff

    # Element-type checks
    @test Hostile.first_eltype_violation(true, :Float32, nothing) === nothing
    @test Hostile.first_eltype_violation(BitVector([true, false]), :Float32, nothing) === nothing
    @test Hostile.first_eltype_violation(Bool[true], :Float64, nothing) === nothing
    @test Hostile.first_eltype_violation(1.0f0, :Float32, nothing) === nothing
    @test Hostile.first_eltype_violation(ComplexF32(1, 2), :Float32, nothing) === nothing
    @test Hostile.first_eltype_violation(1.0, :Float32, nothing) == "Float64"
    @test Hostile.first_eltype_violation(Real[1.0f0], :Float32, nothing) == "Real"
    @test Hostile.first_eltype_violation(Real[1], :Int, nothing) == "Real"
    @test Hostile.first_eltype_violation(1.5, :Int, nothing) === nothing
    @test Hostile.first_eltype_violation(42, :Int, nothing) === nothing

    # Finiteness checks
    @test Hostile.numeric_finite((1.0, [2.0, 3.0], (a = 4.0, b = true)), nothing) === true
    @test Hostile.numeric_finite((1.0, [2.0, NaN]), nothing) === false
    @test Hostile.numeric_finite((a = Inf,), nothing) === false
end

foreach(d -> rm(d; recursive = true, force = true), MADE)
rm(ROOT; recursive = true, force = true)
