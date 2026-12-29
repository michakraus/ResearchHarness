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
atexit() do
    foreach(d -> rm(d; recursive = true, force = true), MADE)
    rm(ROOT; recursive = true, force = true)
end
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

"Extract the full run directory path from `hostile.jl` stdout, preserving spaces."
function extract_rundir(out::AbstractString)
    m = match(r"run directory ([^\r\n]+)", out)
    return m === nothing ? "" : String(m[1])
end

"Return the hostile runs directory corresponding to `env` (honoring an overridden `HOME`)."
function runs_root_for(env)
    home = nothing
    for p in env
        first(p) == "HOME" && (home = last(p))
    end
    return home === nothing ? RUNS_DIR : joinpath(String(home), "Research", ".scratch", "hostile")
end

"Whether `path` is a direct child directory of `runs_root` (safe to schedule for recursive removal)."
function is_run_subdir(path::AbstractString, runs_root::AbstractString = RUNS_DIR)
    isempty(path) && return false
    raw_root = rstrip(normpath(abspath(runs_root)), '/')
    norm_root = isempty(raw_root) ? "/" : String(raw_root)
    raw_path = rstrip(normpath(abspath(path)), '/')
    norm_path = isempty(raw_path) ? "/" : String(raw_path)
    return dirname(norm_path) == norm_root && norm_path != norm_root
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
    rundir = extract_rundir(o)
    is_run_subdir(rundir, runs_root_for(env)) && push!(MADE, rundir)
    return (; code = p.exitcode, signal = p.termsignal, out = o, err = String(take!(err)), run = rundir)
end

lines(out, prefix) = [String(l) for l in split(out, '\n') if startswith(l, prefix)]
verdict(out) = only(lines(out, "Verdict: "))
mod(name, body) = "module $name\n$body\nend\n"
pid_alive(pid::Integer) = ccall(:kill, Cint, (Cint, Cint), Cint(pid), Cint(0)) == 0

struct _NoConvReal <: Real end
Base.isfinite(::_NoConvReal) = true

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
    badname_path = mkpath(joinpath(ROOT, "badname_path"))
    git(badname_path, "init", "-q", ".")
    write(joinpath(badname_path, "Project.toml"), "name = \"../victim\"\n")
    badname_slash = mkpath(joinpath(ROOT, "badname_slash"))
    git(badname_slash, "init", "-q", ".")
    write(joinpath(badname_slash, "Project.toml"), "name = \"a/b\"\n")
    badname_space = mkpath(joinpath(ROOT, "badname_space"))
    git(badname_space, "init", "-q", ".")
    write(joinpath(badname_space, "Project.toml"), "name = \"a b\"\n")

    runs() = isdir(RUNS_DIR) ? filter(d -> startswith(d, "HArgs-") || startswith(d, "HNoGit-"), readdir(RUNS_DIR)) : String[]
    before = runs()

    for (args, needle) in [
        (String[], "missing <package>"),
        ([repo], "missing <base>"),
        ([repo, "HEAD"], "missing <cases.jl>"),
        ([repo, "HEAD", good_cases, "extra"], "one <package>, one <base>, and one <cases.jl>, not"),
        ([repo, "HEAD", good_cases, "--bogus"], "unknown option --bogus"),
        ([repo, "HEAD", good_cases, "--timeout", "0"], "`--timeout` needs a positive finite number of seconds"),
        ([repo, "HEAD", good_cases, "--timeout", "-5"], "`--timeout` needs a positive finite number of seconds"),
        ([repo, "HEAD", good_cases, "--timeout", "NaN"], "`--timeout` needs a positive finite number of seconds"),
        ([repo, "HEAD", good_cases, "--timeout", "Inf"], "`--timeout` needs a positive finite number of seconds"),
        ([repo, "HEAD", good_cases, "--timeout", "-Inf"], "`--timeout` needs a positive finite number of seconds"),
        ([repo, "HEAD", good_cases, "--timeout", "abc"], "`--timeout` needs a positive finite number of seconds"),
        ([repo, "HEAD", good_cases, "--timeout"], "`--timeout` needs a positive finite number of seconds"),
        ([repo, "-f", good_cases], "unknown option -f"),
        (["", "HEAD", good_cases], "<package> is empty"),
        ([repo, "HEAD", ""], "<cases.jl> is empty"),
        ([repo, "", good_cases], "<base> is empty"),
        ([repo, "no-such-ref", good_cases], "<base> no-such-ref is no commit of"),
        ([joinpath(ROOT, "missing_pkg"), "HEAD", good_cases], "is not a directory"),
        ([nogit, "HEAD", good_cases], "is not a git repository"),
        ([noproject, "HEAD", good_cases], "has no Project.toml"),
        ([noname, "HEAD", good_cases], "Project.toml has no name"),
        ([badname_path, "HEAD", good_cases], "has invalid package name \"../victim\""),
        ([badname_slash, "HEAD", good_cases], "has invalid package name \"a/b\""),
        ([badname_space, "HEAD", good_cases], "has invalid package name \"a b\""),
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

    # Unit checks for validate_cases — each asserts its own refusing guard's phrase
    ok_args = (T, s) -> (T(s),)
    ok_call = (x,) -> x
    function expect_invalid(raw, phrase)
        res = Hostile.validate_cases(raw)
        @test res isa String
        @test occursin(phrase, res)
    end
    expect_invalid(nothing, "must evaluate to a vector of NamedTuples")
    expect_invalid(
        (name = "a", args = ok_args, call = ok_call, range = (1.0, 2.0)),
        "must evaluate to a vector of NamedTuples",
    )
    expect_invalid(Vector{Any}(undef, 1), "case #1 is undefined")
    expect_invalid(["not a namedtuple"], "case #1 must be a NamedTuple")
    expect_invalid([(args = ok_args, call = ok_call, range = (1.0, 2.0))], "missing required field :name")
    expect_invalid([(name = "a", call = ok_call, range = (1.0, 2.0))], "missing required field :args")
    expect_invalid([(name = "a", args = ok_args, range = (1.0, 2.0))], "missing required field :call")
    expect_invalid([(name = "a", args = ok_args, call = ok_call)], "missing required field :range")
    expect_invalid(
        [(name = "a", args = ok_args, call = ok_call, range = (1.0, 2.0), extra = 1)],
        "has unknown field :extra",
    )
    expect_invalid([(name = "", args = ok_args, call = ok_call, range = (1.0, 2.0))], "name must be a non-empty string")
    expect_invalid(
        [(name = "   ", args = ok_args, call = ok_call, range = (1.0, 2.0))],
        "name must be a non-empty string",
    )
    expect_invalid(
        [(name = "a\nb", args = ok_args, call = ok_call, range = (1.0, 2.0))],
        "name must not contain newlines",
    )
    expect_invalid(
        [(name = "a\rb", args = ok_args, call = ok_call, range = (1.0, 2.0))],
        "name must not contain newlines",
    )
    expect_invalid(
        [
            (name = "dup", args = ok_args, call = ok_call, range = (1.0, 2.0)),
            (name = "dup", args = ok_args, call = ok_call, range = (1.0, 2.0)),
        ],
        "duplicate case name \"dup\"",
    )
    expect_invalid([(name = "a", args = 1, call = ok_call, range = (1.0, 2.0))], "args must be a Function")
    expect_invalid([(name = "a", args = ok_args, call = 1, range = (1.0, 2.0))], "call must be a Function")
    for (bad_range, phrase) in [
        ((0.0, 1.0), "must satisfy finite 0 < lo <= hi"),
        ((-1.0, 1.0), "must satisfy finite 0 < lo <= hi"),
        ((10.0, 1.0), "must satisfy finite 0 < lo <= hi"),
        ((NaN, 1.0), "must satisfy finite 0 < lo <= hi"),
        ((1.0, Inf), "must satisfy finite 0 < lo <= hi"),
        ((-Inf, 1.0), "must satisfy finite 0 < lo <= hi"),
        ((true, true), "range must be a Tuple{Real, Real}"),
        ((1.0,), "range must be a Tuple{Real, Real}"),
        ((_NoConvReal(), _NoConvReal()), "cannot be ordered"),
        ((2^53 + 1, 2^53), "must satisfy finite 0 < lo <= hi"),
        ((2^53 + 1, 2^53 + 1), "rounds outside [lo, hi] in Float64"),
        ((2^53 + 3, 2^53 + 3), "rounds outside [lo, hi] in Float64"),
        ((1, typemax(Int)), "rounds outside [lo, hi] in Float64"),
    ]
        expect_invalid([(name = "a", args = ok_args, call = ok_call, range = bad_range)], phrase)
    end
    # Exact Int bounds and inward-rounded bounds inside [lo_raw, hi_raw] remain accepted
    ok_exact = Hostile.validate_cases([(name = "a", args = ok_args, call = ok_call, range = (1, 2^53))])
    @test ok_exact isa Vector{Hostile.CaseSpec} && ok_exact[1].range == (1.0, Float64(2^53))
    ok_inward = Hostile.validate_cases([(name = "a", args = ok_args, call = ok_call, range = (2^53 + 3, 2^53 + 5))])
    @test ok_inward isa Vector{Hostile.CaseSpec} && ok_inward[1].range == (Float64(2^53 + 4), Float64(2^53 + 4))
    for (bad_omit, phrase) in [
        (Dict(:Float16 => "not supported"), "unknown omit type tag :Float16"),
        (Dict(:Int => ""), "omit reason for :Int must be a non-empty string"),
        (Dict(:Int => "   \t "), "omit reason for :Int must be a non-empty string"),
        (Dict(:Int => "line1\nline2"), "omit reason for :Int must not contain newlines"),
        (Dict(:Int => 42), "omit reason for :Int must be a non-empty string"),
        ((Int = "",), "omit reason for :Int must be a non-empty string"),
        ([:Int], "omit must map type tags to non-empty reason strings"),
    ]
        expect_invalid([(name = "a", args = ok_args, call = ok_call, range = (1.0, 2.0), omit = bad_omit)], phrase)
    end

    # End-to-end subprocess tests for malformed cases exiting 2 with stderr diagnostic
    for (stem, body, needle) in [
        (
            "bad_range",
            "[(name = \"r\", args = (T, s) -> (T(s),), call = (x,) -> HArgs.f(x), range = (0.0, 10.0))]",
            "must satisfy finite 0 < lo <= hi",
        ),
        (
            "reversed_range",
            "[(name = \"r\", args = (T, s) -> (T(s),), call = (x,) -> HArgs.f(x), range = (10.0, 1.0))]",
            "must satisfy finite 0 < lo <= hi",
        ),
        (
            "blank_omit",
            "[(name = \"o\", args = (T, s) -> (T(s),), call = (x,) -> HArgs.f(x), range = (1.0, 10.0), omit = Dict(:Int => \"   \"))]",
            "omit reason for :Int must be a non-empty string",
        ),
        (
            "empty_omit",
            "[(name = \"o\", args = (T, s) -> (T(s),), call = (x,) -> HArgs.f(x), range = (1.0, 10.0), omit = Dict(:Int => \"\"))]",
            "omit reason for :Int must be a non-empty string",
        ),
        (
            "unknown_omit_tag",
            "[(name = \"o\", args = (T, s) -> (T(s),), call = (x,) -> HArgs.f(x), range = (1.0, 10.0), omit = Dict(:Float16 => \"reason\"))]",
            "unknown omit type tag :Float16",
        ),
        (
            "dup_name",
            """
            [
                (name = "same", args = (T, s) -> (T(s),), call = (x,) -> HArgs.f(x), range = (1.0, 10.0)),
                (name = "same", args = (T, s) -> (T(s),), call = (x,) -> HArgs.f(x), range = (1.0, 10.0)),
            ]
            """,
            "duplicate case name \"same\"",
        ),
        ("undef_vec", "Vector{Any}(undef, 1)", "case #1 is undefined"),
        (
            "rounded_range",
            "[(name = \"r\", args = (T, s) -> (T(s),), call = (x,) -> HArgs.f(x), range = (2^53 + 1, 2^53 + 1))]",
            "rounds outside [lo, hi] in Float64",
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
            keep_f64(x) = x
            keep_arr(x) = [x]
            keep_nt(x) = (ok = true, val = x)
            keep_dual(x) = x
            """)],
        ["src/HBadEltype.jl" => mod("HBadEltype", """
            keep_f32(x::Float32) = Float64(x)
            keep_f32(x) = x
            keep_f64(x::Float64) = Float32(x)
            keep_f64(x) = x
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
            (name = "narrow_f64", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HBadEltype.keep_f64(x), range = (1.0, 2.0)),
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
    @test any(l -> occursin("narrow_f64 [T=Float64, scale=1.0]: got Float32, expected Float64", l), fails)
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
        ["src/HThrowReg.jl" => mod("HThrowReg", """
            compute(x) = x + one(x)
            make_arg(x) = x
            """)],
        ["src/HThrowReg.jl" => mod("HThrowReg", """
            compute(x) = throw(DomainError(x, "head regression"))
            make_arg(x) = throw(ArgumentError("bad args on head"))
            """)],
    )
    cf = write_cases(
        "throw_reg_cases",
        """
        [
            (name = "compute", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HThrowReg.compute(x), range = (1.0, 4.0)),
            (name = "bad_args", args = (T, s) -> (HThrowReg.make_arg(T === Int ? round(Int, s) : T(s)),), call = (x,) -> x, range = (1.0, 4.0)),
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
    @test any(l -> occursin("bad_args [T=Float64, scale=1.0]: args error:", l) && occursin("bad args on head", l), fails)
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
            (name = "tiny_ulp", args = (T, s) -> (T === Int ? round(Int, max(1.0, s)) : T(s),), call = (x,) -> HInfoDiff.tiny_ulp(x), range = (1e-4, 2.0)),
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

    # Identical Matrix and IndexCartesian SubArray/Transpose results serialize flat and pass cleanly
    pkg_mat = fixture(
        "HMatrix",
        [
            "src/HMatrix.jl" => mod(
                "HMatrix",
                """
                mat(x) = [x 2x; 3x 4x]
                sub(x) = view([x 2x 3x; 4x 5x 6x], 1:2, 1:2)
                tr(x) = transpose([x 2x; 3x 4x])
                """,
            ),
        ],
        [],
    )
    cf_mat = write_cases(
        "matrix_cases",
        """
        [
            (name = "mat", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HMatrix.mat(x), range = (1.0, 2.0)),
            (name = "sub", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HMatrix.sub(x), range = (1.0, 2.0)),
            (name = "tr", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HMatrix.tr(x), range = (1.0, 2.0)),
        ]
        """,
    )
    r_mat = run_hostile(pkg_mat, "HEAD~1", cf_mat)
    @test r_mat.code == 0
    @test r_mat.signal == 0
    @test isempty(lines(r_mat.out, "FAIL:"))
    @test isempty(lines(r_mat.out, "UNKNOWN:"))
    @test startswith(verdict(r_mat.out), "Verdict: PASS — 0 FAIL, 0 UNKNOWN, ")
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

    # A defect that triggers only on Dual (non-finite primal or non-finite partial) must be caught
    pkg_dual_bug = fixture(
        "HDualBug",
        ["src/HDualBug.jl" => mod("HDualBug", """
            g(x) = x
            g_part(x) = x
            """)],
        ["src/HDualBug.jl" => mod("HDualBug", """
            g(x) = x isa Real && !(x isa Union{Float32, Float64, BigFloat, Int}) ? typeof(x)(NaN, 0.0) : x
            g_part(x) = x isa Real && !(x isa Union{Float32, Float64, BigFloat, Int}) ? typeof(x)(1.0, NaN) : x
            """)];
        with_forwarddiff = true,
    )
    cf_bug = write_cases(
        "dual_bug_cases",
        """
        [
            (name = "dual_nan", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HDualBug.g(x), range = (1.0, 2.0)),
            (name = "dual_nan_partial", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HDualBug.g_part(x), range = (1.0, 2.0)),
        ]
        """,
    )
    r_bug = run_hostile(pkg_dual_bug, "HEAD~1", cf_bug)
    @test r_bug.code == 1
    @test any(l -> occursin("dual_nan [T=Dual, scale=1.0]", l), lines(r_bug.out, "FAIL: non-finite result: "))
    @test any(l -> occursin("dual_nan_partial [T=Dual, scale=1.0]", l), lines(r_bug.out, "FAIL: non-finite result: "))

    # Declared ForwardDiff that fails to load surfaces its load error instead of claiming absence
    broken_fd_dir = mkpath(joinpath(ROOT, "BrokenForwardDiff"))
    broken_fd_uuid = string(uuid5(UUID("7b4e9c1a-3d2f-4e8a-9b1c-5d6e7f8a9b0c"), "BrokenForwardDiffStub"))
    files!(
        broken_fd_dir,
        [
            "Project.toml" => "name = \"ForwardDiff\"\nuuid = \"$broken_fd_uuid\"\nversion = \"0.1.0\"\n",
            "src/ForwardDiff.jl" => "module ForwardDiff\nerror(\"broken ForwardDiff load\")\nend\n",
        ],
    )
    bp = repr(broken_fd_dir)
    pkg_broken_fd = fixture(
        "HBrokenFD",
        [
            "src/HBrokenFD.jl" => mod("HBrokenFD", "f(x) = x"),
            "test/Project.toml" => "[deps]\nForwardDiff = \"$broken_fd_uuid\"\n\n[sources]\nForwardDiff = { path = $bp }\n",
            "test/Manifest.toml" => "julia_version = \"$VERSION\"\nmanifest_format = \"2.0\"\n\n[[deps.ForwardDiff]]\npath = $bp\nuuid = \"$broken_fd_uuid\"\nversion = \"0.1.0\"\n",
        ],
        [],
    )
    cf_broken_fd = write_cases(
        "broken_fd_cases",
        "[(name = \"f\", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HBrokenFD.f(x), range = (1.0, 2.0))]",
    )
    r_broken_fd = run_hostile(pkg_broken_fd, "HEAD~1", cf_broken_fd)
    @test r_broken_fd.code == 0
    @test r_broken_fd.signal == 0
    broken_infos = lines(r_broken_fd.out, "INFO: ")
    @test !any(l -> occursin("ForwardDiff is not available", l), broken_infos)
    @test any(l -> occursin("ForwardDiff failed to load", l) && occursin("broken ForwardDiff load", l), broken_infos)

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

    # Base fails to load -> UNKNOWN, exit 3 (when head has no FAIL)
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

    # Base fails to load while head returns NaN and wrong element type -> FAIL, exit 1 (keeps UNKNOWN)
    pkg_bhead = fixture(
        "HBaseFailHeadBad",
        ["src/HBaseFailHeadBad.jl" => mod("HBaseFailHeadBad", "error(\"broken base load\")")],
        [
            "src/HBaseFailHeadBad.jl" => mod(
                "HBaseFailHeadBad",
                """
                f_nan(x) = x / zero(x) - x / zero(x)
                f_widen(x::Float32) = Float64(x)
                f_widen(x) = x
                """,
            ),
        ],
    )
    cf_bhead = write_cases(
        "bhead_cases",
        """
        [
            (name = "nan_case", args = (T, s) -> (T(s),), call = (x,) -> HBaseFailHeadBad.f_nan(x), range = (1.0, 2.0), omit = Dict(:Int => "float test")),
            (name = "widen_case", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HBaseFailHeadBad.f_widen(x), range = (1.0, 2.0)),
        ]
        """,
    )
    r_bhead = run_hostile(pkg_bhead, "HEAD~1", cf_bhead)
    @test r_bhead.code == 1
    @test r_bhead.signal == 0
    @test any(l -> occursin("broken base load", l), lines(r_bhead.out, "UNKNOWN: the base does not load: "))
    @test any(l -> occursin("nan_case [T=Float64, scale=1.0]", l), lines(r_bhead.out, "FAIL: non-finite result: "))
    @test any(
        l -> occursin("widen_case [T=Float32, scale=1.0]: got Float64, expected Float32", l),
        lines(r_bhead.out, "FAIL: wrong element type: "),
    )
    @test startswith(verdict(r_bhead.out), "Verdict: FAIL — ")
    @test occursin("1 UNKNOWN", verdict(r_bhead.out))

    # Target package named JSON failing to load during driver's include(SCRIPT) reports load failure
    pkg_json_fail = fixture(
        "JSON",
        ["src/JSON.jl" => mod("JSON", "error(\"broken JSON base\")")],
        ["src/JSON.jl" => mod("JSON", "error(\"broken JSON head\")")],
    )
    cf_json_fail = write_cases(
        "json_fail_cases",
        "[(name = \"f\", args = (T, s) -> (T(s),), call = (x,) -> x, range = (1.0, 2.0))]",
    )
    r_json_fail = run_hostile(pkg_json_fail, "HEAD~1", cf_json_fail)
    @test r_json_fail.code == 1
    @test r_json_fail.signal == 0
    @test any(l -> occursin("broken JSON head", l), lines(r_json_fail.out, "FAIL: the head does not load: "))
    @test any(l -> occursin("broken JSON base", l), lines(r_json_fail.out, "UNKNOWN: the base does not load: "))
    @test startswith(verdict(r_json_fail.out), "Verdict: FAIL — 1 FAIL, 1 UNKNOWN, ")

    # Timeout -> UNKNOWN, exit 3, and child process groups exit
    to_pids_file = joinpath(ROOT, "timeout_pids.txt")
    pkg_to = fixture(
        "HTimeout",
        [
            "src/HTimeout.jl" => mod(
                "HTimeout",
                """
                function slow(x)
                    open($(repr(to_pids_file)), "a") do io
                        println(io, getpid())
                        flush(io)
                    end
                    sleep(30)
                    return x
                end
                """,
            ),
        ],
        [],
    )
    cf_to = write_cases("timeout_cases", "[(name = \"slow\", args = (T, s) -> (T(s),), call = (x,) -> HTimeout.slow(x), range = (1.0, 2.0))]")
    r_to = run_hostile(pkg_to, "HEAD~1", cf_to, "--timeout", "5")
    @test r_to.code == 3
    @test !isempty(lines(r_to.out, "UNKNOWN: "))
    @test any(l -> occursin("timed out", l), lines(r_to.out, "UNKNOWN: "))
    @test startswith(verdict(r_to.out), "Verdict: UNKNOWN — 0 FAIL, ")
    if isfile(to_pids_file)
        to_pids = [parse(Int, l) for l in filter(!isempty, split(read(to_pids_file, String), '\n'))]
        @test timedwait(() -> !any(pid_alive, to_pids), 5.0) === :ok
    end

    # Deterministic timeout expiry with an injected fake clock
    fake_t = Ref(0.0)
    killed_groups = Int[]
    p_sleep = run(Cmd(`$(Base.julia_cmd()) --startup-file=no -e 'sleep(30)'`; detach = true); wait = false)
    g_sleep = getpid(p_sleep)
    try
        ends_fake = Dict{String, Hostile.End}()
        Hostile.wait_sides!(
            ends_fake,
            Dict("base" => p_sleep),
            Dict("base" => g_sleep),
            5.0;
            clock = () -> (fake_t[] += 3.0),
            poll = 0.01,
            terminate! = g -> (push!(killed_groups, g); Hostile.terminate_group(g)),
        )
        @test killed_groups == [g_sleep]
        @test ends_fake["base"].killed === true
        @test timedwait(() -> !pid_alive(g_sleep), 5.0) === :ok
    finally
        pid_alive(g_sleep) && Hostile.signal_group(g_sleep, Base.SIGKILL)
        try
            wait(p_sleep)
        catch
        end
    end

    # Deterministic STOP_SIGNAL break in wait_sides! (clock never reaches timeout)
    p_sig_unit = run(Cmd(`$(Base.julia_cmd()) --startup-file=no -e 'sleep(1)'`; detach = true); wait = false)
    g_sig_unit = getpid(p_sig_unit)
    try
        Hostile.STOP_SIGNAL[] = Cint(Base.SIGHUP)
        ends_sig_unit = Dict{String, Hostile.End}()
        Hostile.wait_sides!(
            ends_sig_unit,
            Dict("base" => p_sig_unit),
            Dict("base" => g_sig_unit),
            60.0;
            clock = () -> 0.0,
            poll = 0.01,
        )
        @test isempty(ends_sig_unit)
    finally
        Hostile.STOP_SIGNAL[] = Cint(0)
        pid_alive(g_sig_unit) && Hostile.signal_group(g_sig_unit, Base.SIGKILL)
        try
            wait(p_sig_unit)
        catch
        end
    end

    # Orphaned child process in a side's group is cleaned up even after the leader exits
    if Sys.isunix()
        # SIGTERM-ignoring descendant is escalated to SIGKILL after grace
        p_ign = run(Cmd(`sh -c 'trap "" TERM; sleep 30 </dev/null >/dev/null 2>&1'`; detach = true); wait = false)
        g_ign = getpid(p_ign)
        try
            @test timedwait(() -> pid_alive(g_ign), 2.0) === :ok
            Hostile.terminate_group(g_ign; grace = 0.2)
            wait(p_ign)
            @test timedwait(() -> !pid_alive(g_ign), 5.0) === :ok
        finally
            pid_alive(g_ign) && Hostile.signal_group(g_ign, Base.SIGKILL)
            try
                wait(p_ign)
            catch
            end
        end

        orphan_unit_file = joinpath(ROOT, "orphan_unit_pid.txt")
        p_orphan = run(
            Cmd(`sh -c 'sleep 30 </dev/null >/dev/null 2>&1 & echo $! > "$1"; exit 0' _ $orphan_unit_file`; detach = true);
            wait = false,
        )
        g_orphan = getpid(p_orphan)
        orphan_unit_pid = 0
        term_calls = Int[]
        try
            ends_orphan = Dict{String, Hostile.End}()
            Hostile.wait_sides!(
                ends_orphan,
                Dict("base" => p_orphan),
                Dict("base" => g_orphan),
                10.0;
                poll = 0.01,
                terminate! = g -> (push!(term_calls, g); Hostile.terminate_group(g)),
            )
            orphan_unit_pid = parse(Int, strip(read(orphan_unit_file, String)))
            @test ends_orphan["base"].killed === false
            @test term_calls == [g_orphan]
            @test timedwait(() -> !pid_alive(orphan_unit_pid), 5.0) === :ok
        finally
            orphan_unit_pid > 0 && pid_alive(orphan_unit_pid) && Hostile.signal_group(g_orphan, Base.SIGKILL)
        end

        # cleanup_sides! (run_sides finally) also terminates groups whose leaders already exited
        orphan_fin_file = joinpath(ROOT, "orphan_fin_pid.txt")
        p_orphan_fin = run(
            Cmd(`sh -c 'sleep 30 </dev/null >/dev/null 2>&1 & echo $! > "$1"; exit 0' _ $orphan_fin_file`; detach = true);
            wait = false,
        )
        g_orphan_fin = getpid(p_orphan_fin)
        push!(Hostile.ACTIVE_GROUPS, g_orphan_fin)
        orphan_fin_pid = 0
        try
            @test timedwait(() -> !process_running(p_orphan_fin) && isfile(orphan_fin_file), 5.0) === :ok
            orphan_fin_pid = parse(Int, strip(read(orphan_fin_file, String)))
            @test pid_alive(orphan_fin_pid)
            Hostile.cleanup_sides!(Dict("base" => p_orphan_fin), Dict("base" => g_orphan_fin))
            @test !(g_orphan_fin in Hostile.ACTIVE_GROUPS)
            @test timedwait(() -> !pid_alive(orphan_fin_pid), 5.0) === :ok
        finally
            filter!(!=(g_orphan_fin), Hostile.ACTIVE_GROUPS)
            orphan_fin_pid > 0 && pid_alive(orphan_fin_pid) && Hostile.signal_group(g_orphan_fin, Base.SIGKILL)
        end

        # End-to-end: side spawns a background child in its process group then exits
        orphan_e2e_file = joinpath(ROOT, "orphan_e2e_pid.txt")
        pkg_orphan = fixture(
            "HOrphan",
            ["src/HOrphan.jl" => mod("HOrphan", "f(x) = x")],
            [
                "src/HOrphan.jl" => mod(
                    "HOrphan",
                    """
                    const SPAWNED = Ref(false)
                    const ORPHAN_FILE = $(repr(orphan_e2e_file))
                    function f(x)
                        if !SPAWNED[]
                            SPAWNED[] = true
                            run(`sh -c 'sleep 30 </dev/null >/dev/null 2>&1 & echo \$! >> "\$1"' _ \$ORPHAN_FILE`)
                        end
                        return x
                    end
                    """,
                ),
            ],
        )
        cf_orphan = write_cases(
            "orphan_cases",
            "[(name = \"f\", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HOrphan.f(x), range = (1.0, 2.0))]",
        )
        r_orphan = run_hostile(pkg_orphan, "HEAD~1", cf_orphan)
        @test r_orphan.code == 0
        @test isfile(orphan_e2e_file)
        orphan_pids = [parse(Int, l) for l in filter(!isempty, split(read(orphan_e2e_file, String), '\n'))]
        @test !isempty(orphan_pids)
        try
            @test timedwait(() -> !any(pid_alive, orphan_pids), 5.0) === :ok
        finally
            for pid in orphan_pids
                pid_alive(pid) && ccall(:kill, Cint, (Cint, Cint), Cint(pid), Cint(Base.SIGKILL))
            end
        end
    end

    # SIGTERM and SIGHUP forward termination to detached child groups and clean scratch copies
    for (sig_name, sig) in (Sys.isunix() ? [("SIGTERM", Base.SIGTERM), ("SIGHUP", Base.SIGHUP)] : Tuple{String, Int}[])
        pids_file = joinpath(ROOT, "sig_$(sig_name)_pids.txt")
        pkg_sig = fixture(
            "HSig$sig_name",
            [
                "src/HSig$sig_name.jl" => mod(
                    "HSig$sig_name",
                    """
                    function slow(x)
                        open($(repr(pids_file)), "a") do io
                            println(io, getpid())
                            flush(io)
                        end
                        sleep(30)
                        return x
                    end
                    """,
                ),
            ],
            [],
        )
        cf_sig = write_cases(
            "sig_$(sig_name)_cases",
            "[(name = \"slow\", args = (T, s) -> (T(s),), call = (x,) -> HSig$sig_name.slow(x), range = (1.0, 2.0))]",
        )
        out_path = joinpath(ROOT, "sig_$(sig_name)_out.txt")
        out_io = open(out_path, "w")
        cmd_sig = `$(Base.julia_cmd()) --startup-file=no --color=no $SCRIPT $pkg_sig 'HEAD~1' $cf_sig --timeout 60`
        proc_sig = run(pipeline(ignorestatus(cmd_sig); stdout = out_io, stderr = out_io); wait = false)
        parent_pid = getpid(proc_sig)
        child_pids = Int[]
        sig_rundir = ""
        try
            deadline = time() + 60.0
            while time() < deadline
                if isfile(pids_file)
                    child_pids = [parse(Int, l) for l in filter(!isempty, split(read(pids_file, String), '\n'))]
                    length(child_pids) >= 2 && break
                end
                process_running(proc_sig) || break
                sleep(0.1)
            end
            @test length(child_pids) >= 2
            ccall(:kill, Cint, (Cint, Cint), Cint(parent_pid), Cint(sig))
            wait(proc_sig)
            close(out_io)
            o_sig = read(out_path, String)
            if proc_sig.exitcode != 128 + sig || proc_sig.termsignal != 0
                println(stderr, "hostile-test ($sig_name) output:\n", o_sig)
            end
            @test proc_sig.exitcode == 128 + sig
            @test proc_sig.termsignal == 0
            sig_rundir = extract_rundir(o_sig)
            is_run_subdir(sig_rundir) && push!(MADE, sig_rundir)
            @test timedwait(() -> !any(pid_alive, child_pids), 5.0) === :ok
            @test !isempty(sig_rundir)
            @test isdir(sig_rundir)
            @test !any(startswith("HSig$(sig_name)-base-"), readdir(sig_rundir))
            @test !any(startswith("HSig$(sig_name)-head"), readdir(sig_rundir))
            @test !isfile(joinpath(sig_rundir, "base.json"))
            @test !isfile(joinpath(sig_rundir, "head.json"))
        finally
            isopen(out_io) && close(out_io)
            for pid in child_pids
                pid_alive(pid) && Hostile.signal_group(pid, Base.SIGKILL)
            end
        end
    end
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
    # Also confirm caller GIT_DIR does not hijack git -C calls
    r = run_hostile(pkg, "HEAD~1", cf; env = ("GIT_DIR" => joinpath(ROOT, "no_such_git_dir"),))
    @test r.code == 0
    @test isempty(lines(r.out, "FAIL:"))
    @test git_read(pkg, "status", "--porcelain", "--ignored") == status_before
    @test !any(startswith("HMod-base-"), readdir(r.run))
    @test !any(startswith("HMod-head"), readdir(r.run))

    # Foreign test/Manifest.toml on head removes a tracked Manifest.toml present only on base
    pkg_fm = mkpath(joinpath(ROOT, "HForeignBaseManifest"))
    fm_uuid = string(uuid5(UUID("8a4d2c6e-1f3b-4a5c-9d7e-0f1a2b3c4d5e"), "HForeignBaseManifest"))
    git(pkg_fm, "init", "-q", ".")
    files!(
        pkg_fm,
        [
            "Project.toml" => "name = \"HForeignBaseManifest\"\nuuid = \"$fm_uuid\"\nversion = \"0.1.0\"\n",
            "src/HForeignBaseManifest.jl" => mod("HForeignBaseManifest", "f(x) = x"),
            "Manifest.toml" => "julia_version = \"1.0.0\"\nmanifest_format = \"2.0\"\n\n[deps]\n",
            "test/Manifest.toml" => "julia_version = \"1.0.0\"\nmanifest_format = \"2.0\"\n\n[deps]\n",
        ],
    )
    git(pkg_fm, "add", "--all")
    git(pkg_fm, "commit", "-q", "-m", "base with root and test manifests")
    git(pkg_fm, "rm", "-q", "Manifest.toml")
    git(pkg_fm, "commit", "-q", "-m", "drop root manifest on head")
    cf_fm = write_cases(
        "foreign_base_manifest",
        "[(name = \"f\", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HForeignBaseManifest.f(x), range = (1.0, 2.0))]",
    )
    r_fm = run_hostile(pkg_fm, "HEAD~1", cf_fm)
    @test r_fm.code == 0
    @test isempty(lines(r_fm.out, "FAIL:"))
    @test occursin("test/Manifest.toml is resolved by another Julia", r_fm.out)
    @test Hostile.JSON.parsefile(joinpath(r_fm.run, "base.json"))["manifest"] === false

    # Relative sibling path dependency in head Manifest.toml is rewritten when relocating to basetree
    sib_dir = mkpath(joinpath(ROOT, "HSibling"))
    sib_uuid = string(uuid5(UUID("7b4e9c1a-3d2f-4e8a-9b1c-5d6e7f8a9b0c"), "HSiblingDep"))
    files!(
        sib_dir,
        [
            "Project.toml" => "name = \"HSibling\"\nuuid = \"$sib_uuid\"\nversion = \"0.1.0\"\n",
            "src/HSibling.jl" => mod("HSibling", "triple(x) = x + x + x"),
        ],
    )
    pkg_rel = fixture(
        "HRelDep",
        ["src/HRelDep.jl" => mod("HRelDep", "using HSibling\nf(x) = HSibling.triple(x)")],
        [];
        project = "\n[deps]\nHSibling = \"$sib_uuid\"\n",
    )
    write(
        joinpath(pkg_rel, "Manifest.toml"),
        """
        julia_version = "$VERSION"
        manifest_format = "2.0"

        [[deps.HSibling]]
        path = "../HSibling"
        uuid = "$sib_uuid"
        version = "0.1.0"
        """,
    )
    cf_rel = write_cases(
        "rel_dep_cases",
        "[(name = \"triple\", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HRelDep.f(x), range = (1.0, 2.0))]",
    )
    r_rel = run_hostile(pkg_rel, "HEAD~1", cf_rel)
    @test r_rel.code == 0
    @test r_rel.signal == 0
    @test isempty(lines(r_rel.out, "FAIL:"))
    @test isempty(lines(r_rel.out, "UNKNOWN:"))
    @test Hostile.JSON.parsefile(joinpath(r_rel.run, "base.json"))["manifest"] === true

    # Relative sibling dependency in test/Project.toml [sources] (no root Manifest.toml) works in basetree and headcopy
    pkg_test_src = fixture(
        "HRelTestSrc",
        [
            "src/HRelTestSrc.jl" => mod("HRelTestSrc", "f(x) = x + one(x)"),
            "test/Project.toml" => """
                [deps]
                HSibling = "$sib_uuid"

                [sources]
                HSibling = { path = "../../HSibling" }
                """,
        ],
        [],
    )
    cf_test_src = write_cases(
        "rel_test_src_cases",
        """
        using HSibling
        [
            (name = "sib_test", args = (T, s) -> (T === Int ? round(Int, s) : T(s),), call = (x,) -> HSibling.triple(HRelTestSrc.f(x)), range = (1.0, 2.0)),
        ]
        """,
    )
    r_test_src = run_hostile(pkg_test_src, "HEAD~1", cf_test_src)
    @test r_test_src.code == 0
    @test r_test_src.signal == 0
    @test isempty(lines(r_test_src.out, "FAIL:"))
    @test isempty(lines(r_test_src.out, "UNKNOWN:"))
    @test startswith(verdict(r_test_src.out), "Verdict: PASS — 0 FAIL, 0 UNKNOWN, ")

    # HOME with spaces captures the full run directory and schedules cleanup safely
    spaced_home = mkpath(joinpath(ROOT, "home with spaces"))
    r_sp = run_hostile(
        pkg,
        "HEAD~1",
        cf;
        env = (
            "HOME" => spaced_home,
            "RESEARCH_HARNESS_JULIA" => Hostile.HARNESS_ENV,
            "JULIA_DEPOT_PATH" => join(DEPOT_PATH, Sys.iswindows() ? ';' : ':'),
        ),
    )
    @test r_sp.code == 0
    @test occursin("home with spaces", r_sp.run)
    @test isdir(r_sp.run)
    @test r_sp.run in MADE
end

@testset "unit checks for comparison, finiteness, eltype, and exception unwrapping" begin
    # Unwrapping nested LoadError around InterruptException
    nested = LoadError("a.jl", 1, LoadError("b.jl", 2, InterruptException()))
    @test Hostile.unwrap_exception(nested) isa InterruptException
    @test Hostile.unwrap_exception(ArgumentError("x")) isa ArgumentError

    # 8-ULP tolerance boundary, unit floor below 1.0, and overflow-safe BigFloat comparison
    enc(x) = Hostile.encode_value(x, nothing)
    eps64 = BigFloat(eps(Float64))
    @test Hostile.values_close(enc(1.0), enc(1.0 + 7 * eps(Float64)), eps64)[1] === :same
    @test Hostile.values_close(enc(1.0), enc(1.0 + 10 * eps(Float64)), eps64)[1] === :value_diff
    @test Hostile.values_close(enc(1e-4), enc(1e-4 + 4 * eps(Float64)), eps64)[1] === :same
    @test Hostile.values_close(enc(1e-4), enc(1e-4 + 10 * eps(Float64)), eps64)[1] === :value_diff
    @test Hostile.values_close(enc(1e308), enc(-1e308), eps64)[1] === :value_diff
    @test Hostile.values_close(enc(1), enc(1), eps64)[1] === :same
    @test Hostile.values_close(enc(1), enc(2), eps64)[1] === :value_diff
    @test Hostile.values_close(enc(1), enc(1.0), eps64)[1] === :type_diff
    @test Hostile.values_close(enc(Complex(1.0, 2.0)), enc(Complex(1.0 + 2 * eps(Float64), 2.0)), eps64)[1] === :same
    @test Hostile.values_close(enc(Complex(1.0, 2.0)), enc(Complex(1.5, 2.0)), eps64)[1] === :value_diff
    @test Hostile.values_close(enc([1.0, 2.0]), enc([1.0, 2.0]), eps64)[1] === :same
    @test Hostile.values_close(enc([1.0, 2.0]), enc([1.0, 3.0]), eps64)[1] === :value_diff
    @test Hostile.values_close(enc((a = 1.0,)), enc((a = 2.0,)), eps64)[1] === :value_diff

    # Multi-dimensional and IndexCartesian arrays flatten elems before JSON roundtrip
    for arr in (
        [1.0 2.0; 3.0 4.0],
        view([1.0 2.0 3.0; 4.0 5.0 6.0], 1:2, 1:2),
        transpose([1.0 2.0; 3.0 4.0]),
        fill(1.0),
    )
        e_arr = enc(arr)
        @test e_arr["elems"] isa Vector
        j_arr = Hostile.JSON.parse(Hostile.JSON.json(e_arr))
        @test j_arr["size"] == collect(Int, size(arr))
        @test all(el -> el isa AbstractDict, j_arr["elems"])
        @test Hostile.values_close(j_arr, j_arr, eps64) == (:same, "")
    end
    j_sub_a = Hostile.JSON.parse(Hostile.JSON.json(enc(view([1.0 2.0 3.0; 4.0 5.0 6.0], 1:2, 1:2))))
    j_sub_b = Hostile.JSON.parse(Hostile.JSON.json(enc(view([1.0 9.0 3.0; 4.0 5.0 6.0], 1:2, 1:2))))
    @test Hostile.values_close(j_sub_a, j_sub_b, eps64)[1] === :value_diff

    # relocate_manifest rewrites external/missing relative paths and preserves in-tree subpackages
    rm_root = mkpath(joinpath(ROOT, "relocate_unit"))
    rm_pkg = mkpath(joinpath(rm_root, "Pkg"))
    rm_dest_dir = mkpath(joinpath(rm_root, "dest"))
    mkpath(joinpath(rm_dest_dir, "sub", "Present"))
    rm_src = joinpath(rm_pkg, "Manifest.toml")
    rm_dst = joinpath(rm_dest_dir, "Manifest.toml")
    write(
        rm_src,
        """
        julia_version = "$VERSION"
        manifest_format = "2.0"

        [[deps.Ext]]
        path = "../Sibling"
        uuid = "11111111-1111-1111-1111-111111111111"

        [[deps.InTree]]
        path = "sub/Present"
        uuid = "22222222-2222-2222-2222-222222222222"

        [[deps.MissingInTree]]
        path = "sub/Absent"
        uuid = "33333333-3333-3333-3333-333333333333"
        """,
    )
    @test Hostile.relocate_manifest(rm_src, rm_dst, rm_pkg) === true
    reloc = Hostile.TOML.parsefile(rm_dst)["deps"]
    @test reloc["Ext"][1]["path"] == normpath(abspath(joinpath(rm_pkg, "../Sibling")))
    @test reloc["InTree"][1]["path"] == "sub/Present"
    @test reloc["MissingInTree"][1]["path"] == normpath(abspath(joinpath(rm_pkg, "sub/Absent")))
    rm_src_plain = joinpath(rm_pkg, "Manifest-plain.toml")
    rm_dst_plain = joinpath(rm_dest_dir, "Manifest-plain.toml")
    write(rm_src_plain, "julia_version = \"$VERSION\"\nmanifest_format = \"2.0\"\n\n[deps]\n")
    @test Hostile.relocate_manifest(rm_src_plain, rm_dst_plain, rm_pkg) === false

    # Symlink destinations are unlinked and replaced rather than writing through to targets
    if Sys.isunix()
        victim_changed = joinpath(rm_root, "victim_changed.toml")
        victim_plain = joinpath(rm_root, "victim_plain.toml")
        write(victim_changed, "sentinel = \"untouched-changed\"\n")
        write(victim_plain, "sentinel = \"untouched-plain\"\n")
        sym_changed = joinpath(rm_dest_dir, "Manifest-sym-changed.toml")
        sym_plain = joinpath(rm_dest_dir, "Manifest-sym-plain.toml")
        symlink(victim_changed, sym_changed)
        symlink(victim_plain, sym_plain)
        @test Hostile.relocate_manifest(rm_src, sym_changed, rm_pkg) === true
        @test !islink(sym_changed)
        @test read(victim_changed, String) == "sentinel = \"untouched-changed\"\n"
        @test Hostile.relocate_manifest(rm_src_plain, sym_plain, rm_pkg) === false
        @test !islink(sym_plain)
        @test read(victim_plain, String) == "sentinel = \"untouched-plain\"\n"
    end

    # relocate_project_sources and relocate_tree_paths rewrite external/missing [sources] and test/Manifest.toml
    rt_root = mkpath(joinpath(ROOT, "relocate_tree_unit"))
    rt_pkg = mkpath(joinpath(rt_root, "Pkg"))
    rt_copy = mkpath(joinpath(rt_root, "Copy"))
    mkpath(joinpath(rt_copy, "test", "local_sub"))
    write(
        joinpath(rt_copy, "Project.toml"),
        """
        name = "Pkg"

        [sources]
        Ext = { path = "../Sib" }
        """,
    )
    write(
        joinpath(rt_copy, "test", "Project.toml"),
        """
        [sources]
        Ext = { path = "../../Sib" }
        Self = { path = ".." }
        Local = { path = "local_sub" }
        Missing = { path = "absent_sub" }
        """,
    )
    write(
        joinpath(rt_copy, "test", "Manifest.toml"),
        """
        julia_version = "$VERSION"
        manifest_format = "2.0"

        [[deps.Ext]]
        path = "../../Sib"
        uuid = "11111111-1111-1111-1111-111111111111"

        [[deps.Self]]
        path = ".."
        uuid = "22222222-2222-2222-2222-222222222222"
        """,
    )
    Hostile.relocate_tree_paths(rt_copy, rt_pkg)
    rt_root_proj = Hostile.TOML.parsefile(joinpath(rt_copy, "Project.toml"))["sources"]
    @test rt_root_proj["Ext"]["path"] == normpath(abspath(joinpath(rt_pkg, "../Sib")))
    rt_test_proj = Hostile.TOML.parsefile(joinpath(rt_copy, "test", "Project.toml"))["sources"]
    @test rt_test_proj["Ext"]["path"] == normpath(abspath(joinpath(rt_pkg, "../Sib")))
    @test rt_test_proj["Self"]["path"] == ".."
    @test rt_test_proj["Local"]["path"] == "local_sub"
    @test rt_test_proj["Missing"]["path"] == normpath(abspath(joinpath(rt_pkg, "test", "absent_sub")))
    rt_test_man = Hostile.TOML.parsefile(joinpath(rt_copy, "test", "Manifest.toml"))["deps"]
    @test rt_test_man["Ext"][1]["path"] == normpath(abspath(joinpath(rt_pkg, "../Sib")))
    @test rt_test_man["Self"][1]["path"] == ".."

    # relocate_tree_paths ignores TOML.ParserError but propagates SystemError and Base.IOError
    for (fname, ext_toml) in (
        (
            "Project.toml",
            """
            name = "Pkg"

            [sources]
            Ext = { path = "../Sib" }
            """,
        ),
        (
            "Manifest.toml",
            """
            julia_version = "$VERSION"
            manifest_format = "2.0"

            [[deps.Ext]]
            path = "../Sib"
            uuid = "11111111-1111-1111-1111-111111111111"
            """,
        ),
    )
        stem = replace(fname, '.' => '_')
        bad_dir = mkpath(joinpath(rt_root, "bad_$stem"))
        write(joinpath(bad_dir, fname), "broken = [unterminated\n")
        @test Hostile.relocate_tree_paths(bad_dir, rt_pkg) === nothing

        if Sys.isunix() && ccall(:geteuid, Cuint, ()) != 0
            unrd_dir = mkpath(joinpath(rt_root, "unrd_$stem"))
            unrd_file = joinpath(unrd_dir, fname)
            write(unrd_file, ext_toml)
            chmod(unrd_file, 0o000)
            try
                @test_throws SystemError Hostile.relocate_tree_paths(unrd_dir, rt_pkg)
            finally
                chmod(unrd_file, 0o644)
            end

            ro_dir = mkpath(joinpath(rt_root, "ro_$stem"))
            write(joinpath(ro_dir, fname), ext_toml)
            chmod(ro_dir, 0o555)
            try
                @test_throws Base.IOError Hostile.relocate_tree_paths(ro_dir, rt_pkg)
            finally
                chmod(ro_dir, 0o755)
            end
        end
    end

    # analyse preserves completed JSON results when a side subsequently receives a signal
    sig_json_dir = mkpath(joinpath(ROOT, "analyse_sig_json"))
    sig_head_fail = Dict(
        "forwarddiff" => false,
        "bigfloat_eps" => string(eps(BigFloat)),
        "cases" => [Dict("name" => "c", "scales" => [1.0], "omit" => Dict())],
        "results" => [
            Dict(
                "case" => "c",
                "type" => "Float64",
                "scale" => 1.0,
                "status" => "ok",
                "input_finite" => true,
                "output_finite" => false,
                "bad_eltype" => nothing,
                "expected_eltype" => "Float64",
                "value" => enc(NaN),
            ),
        ],
    )
    Hostile.write_json(joinpath(sig_json_dir, "head.json"), sig_head_fail)
    sig_out, sig_status, sig_err = Hostile.analyse(
        sig_json_dir,
        Dict("head" => Hostile.End(Base.SIGTERM, 0, false));
        timeout = 10.0,
    )
    @test sig_err === nothing
    @test sig_status == 1
    @test any(startswith("UNKNOWN: head ended by signal "), sig_out)
    @test any(startswith("FAIL: non-finite result: c [T=Float64, scale=1.0]"), sig_out)
    @test startswith(sig_out[end], "Verdict: FAIL — 1 FAIL, 1 UNKNOWN, ")

    sig_json_ok_dir = mkpath(joinpath(ROOT, "analyse_sig_json_ok"))
    sig_head_ok = Dict(
        "forwarddiff" => false,
        "bigfloat_eps" => string(eps(BigFloat)),
        "cases" => [Dict("name" => "c", "scales" => [1.0], "omit" => Dict())],
        "results" => [
            Dict(
                "case" => "c",
                "type" => "Float64",
                "scale" => 1.0,
                "status" => "ok",
                "input_finite" => true,
                "output_finite" => true,
                "bad_eltype" => nothing,
                "expected_eltype" => "Float64",
                "value" => enc(1.0),
            ),
        ],
    )
    Hostile.write_json(joinpath(sig_json_ok_dir, "head.json"), sig_head_ok)
    sig_ok_out, sig_ok_status, sig_ok_err = Hostile.analyse(
        sig_json_ok_dir,
        Dict("head" => Hostile.End(Base.SIGTERM, 0, true));
        timeout = 10.0,
    )
    @test sig_ok_err === nothing
    @test sig_ok_status == 3
    @test any(startswith("UNKNOWN: head timed out after 10.0 s"), sig_ok_out)
    @test startswith(sig_ok_out[end], "Verdict: UNKNOWN — 0 FAIL, 1 UNKNOWN, ")

    # extract_rundir and is_run_subdir handle paths with spaces and reject unsafe paths
    sp_root = "/tmp/home with spaces/Research/.scratch/hostile"
    sp_run = joinpath(sp_root, "Pkg-20261229-123-abc")
    @test extract_rundir("Pkg: /a against HEAD at 123, Julia 1.13, run directory $sp_run\nVerdict: PASS\n") == sp_run
    @test is_run_subdir(sp_run, sp_root) === true
    @test is_run_subdir("/tmp/home", sp_root) === false
    @test is_run_subdir(sp_root, sp_root) === false
    @test is_run_subdir(joinpath(sp_root, "..", "other"), sp_root) === false
    @test is_run_subdir(joinpath(sp_root, "a", "b"), sp_root) === false
    @test is_run_subdir("", sp_root) === false

    # Head-only compare (base === nothing) reports head FAILs and ForwardDiff head load errors
    h_only_fd_err = Dict("forwarddiff" => false, "forwarddiff_error" => "boom", "cases" => Any[], "results" => Any[])
    @test only(Hostile.compare(nothing, h_only_fd_err)) ==
          "INFO: ForwardDiff failed to load on head: boom; skipping :Dual"
    h_only_fd_abs = Dict("forwarddiff" => false, "forwarddiff_error" => nothing, "cases" => Any[], "results" => Any[])
    @test only(Hostile.compare(nothing, h_only_fd_abs)) ==
          "INFO: ForwardDiff is not available in the test environment; skipping :Dual"

    # 512-bit BigFloat precision preservation in encode_value, values_close, and compare
    bf1, bf2, eps512 = setprecision(BigFloat, 512) do
        (BigFloat(1), BigFloat(1) + 10 * eps(BigFloat), eps(BigFloat))
    end
    eb1, eb2 = enc(bf1), enc(bf2)
    @test eb1["val"] != eb2["val"]
    @test Hostile.values_close(eb1, eb2, eps512)[1] === :value_diff
    # compare derives 512-bit precision from bigfloat_eps even without bigfloat_prec
    b_bf = Dict(
        "forwarddiff" => false,
        "bigfloat_eps" => string(eps512),
        "cases" => [Dict("name" => "c", "scales" => [1.0], "omit" => Dict())],
        "results" => [
            Dict(
                "case" => "c",
                "type" => "BigFloat",
                "scale" => 1.0,
                "status" => "ok",
                "input_finite" => true,
                "output_finite" => true,
                "bad_eltype" => nothing,
                "expected_eltype" => "BigFloat",
                "value" => eb1,
            ),
        ],
    )
    h_bf = Dict(
        "forwarddiff" => false,
        "bigfloat_eps" => string(eps512),
        "cases" => [Dict("name" => "c", "scales" => [1.0], "omit" => Dict())],
        "results" => [
            Dict(
                "case" => "c",
                "type" => "BigFloat",
                "scale" => 1.0,
                "status" => "ok",
                "input_finite" => true,
                "output_finite" => true,
                "bad_eltype" => nothing,
                "expected_eltype" => "BigFloat",
                "value" => eb2,
            ),
        ],
    )
    @test any(l -> startswith(l, "INFO: value changed: c [T=BigFloat, scale=1.0]:"), Hostile.compare(b_bf, h_bf))

    # Asymmetric ForwardDiff load-error reporting in compare
    empty_side(fd, err) = Dict("forwarddiff" => fd, "forwarddiff_error" => err, "cases" => Any[], "results" => Any[])
    @test only(Hostile.compare(empty_side(false, "base err"), empty_side(true, nothing))) ==
          "INFO: ForwardDiff failed to load on base: base err; running :Dual on head only"
    @test only(Hostile.compare(empty_side(true, nothing), empty_side(false, "head err"))) ==
          "INFO: ForwardDiff failed to load on head: head err; skipping :Dual"
    @test only(Hostile.compare(empty_side(false, "base err"), empty_side(false, nothing))) ==
          "INFO: ForwardDiff failed to load on base: base err; not available on head; skipping :Dual"
    @test Hostile.compare(empty_side(false, "base err"), empty_side(false, "head err")) == [
        "INFO: ForwardDiff failed to load on base: base err; skipping :Dual",
        "INFO: ForwardDiff failed to load on head: head err; skipping :Dual",
    ]

    # Non-convertible Real and #undef array elements do not throw
    @test enc(_NoConvReal())["kind"] == "other"
    undef_vec = Vector{Any}(undef, 2)
    undef_vec[2] = 1.0
    @test Hostile.numeric_finite(undef_vec, nothing) === true
    @test Hostile.first_eltype_violation(undef_vec, :Float64, nothing) === nothing
    @test Hostile.first_eltype_violation(undef_vec, :Float32, nothing) == "Float64"
    @test enc(undef_vec)["elems"][1]["repr"] == "#undef"

    # Element-type checks (including :Float64)
    @test Hostile.first_eltype_violation(true, :Float32, nothing) === nothing
    @test Hostile.first_eltype_violation(BitVector([true, false]), :Float32, nothing) === nothing
    @test Hostile.first_eltype_violation(Bool[true], :Float64, nothing) === nothing
    @test Hostile.first_eltype_violation(1.0f0, :Float32, nothing) === nothing
    @test Hostile.first_eltype_violation(ComplexF32(1, 2), :Float32, nothing) === nothing
    @test Hostile.first_eltype_violation(1.0, :Float32, nothing) == "Float64"
    @test Hostile.first_eltype_violation(1.0, :Float64, nothing) === nothing
    @test Hostile.first_eltype_violation(ComplexF64(1, 2), :Float64, nothing) === nothing
    @test Hostile.first_eltype_violation(1.0f0, :Float64, nothing) == "Float32"
    @test Hostile.first_eltype_violation(Float32[1.0f0], :Float64, nothing) == "Float32"
    @test Hostile.first_eltype_violation(Real[1.0f0], :Float32, nothing) == "Real"
    @test Hostile.first_eltype_violation(Real[1], :Int, nothing) == "Real"
    @test Hostile.first_eltype_violation(1.5, :Int, nothing) === nothing
    @test Hostile.first_eltype_violation(42, :Int, nothing) === nothing

    # Finiteness checks
    @test Hostile.numeric_finite((1.0, [2.0, 3.0], (a = 4.0, b = true)), nothing) === true
    @test Hostile.numeric_finite((1.0, [2.0, NaN]), nothing) === false
    @test Hostile.numeric_finite((a = Inf,), nothing) === false
end
