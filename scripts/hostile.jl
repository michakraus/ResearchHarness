#!/usr/bin/env julia
#
# Run a package's base and head side by side on hostile numeric inputs — extreme scales within each
# case's stated range, Float32, Float64, BigFloat, Int, and ForwardDiff.Dual when ForwardDiff is
# loadable in the test environment — and compare the results.
#
#   julia --startup-file=no hostile.jl <package> <base> <cases.jl> [--timeout <s>]
#
# <package> is the package's directory: its working tree, as it is, is the head. <base> is a git
# ref of it (not starting with `-`). <cases.jl> evaluates in a fresh module with the package loaded
# to a vector of NamedTuples, each with:
#   name::AbstractString          unique, non-empty, single-line case name
#   args::Function                (T, s) -> Tuple of positional arguments
#   call::Function                (args...) -> result
#   range::Tuple{Real, Real}      (lo, hi) with finite 0 < lo <= hi
#   omit (optional)               mapping from type tag (:Float32, :Float64, :BigFloat, :Int, :Dual)
#                                 to a non-empty, single-line reason string
#
# The base goes with base-tree.jl into <run>/<Pkg>-base-<sha7>, under a unique run directory in
# ~/Research/.scratch/hostile/. A compatible head Manifest.toml goes into the base tree so both
# sides load the same dependency versions, and external or missing relative dependency paths in
# copied project [sources] and manifests are resolved against <package>; foreign manifests are
# left out of a copy as in run-tests.jl, and a head with no Manifest.toml also runs from a copy so
# TestEnv does not write a Manifest.toml into <package>. Each side runs in its own process group
# with --project=<tree>, the harness Julia environment appended to LOAD_PATH, and TestEnv.activate().
# --timeout defaults to 600 s.
# SIGINT, SIGTERM, and SIGHUP forward termination to active child process groups and remove scratch
# copies (SIGTERM and SIGHUP exit 128 + sig); SIGKILL cannot be caught and can leave child groups
# or scratch copies behind.
#
# Output lines:
#   FAIL: non-finite result: <case> [T=<tag>, scale=<s>]
#   FAIL: wrong element type: <case> [T=<tag>, scale=<s>]: got <E>, expected <expected>
#   FAIL: head threw where base returned: <case> [T=<tag>, scale=<s>]: <error>
#   FAIL: the head does not load: <error>
#   UNKNOWN: the base does not load: <error>
#   UNKNOWN: base could not load cases file: <error>
#   UNKNOWN: <side> does not resolve: <error>
#   UNKNOWN: <side> timed out after <n> s
#   UNKNOWN: <side> ended by signal <n>
#   UNKNOWN: <side> gave no result, exit code <n>
#   INFO: ...
#   Verdict: <PASS|FAIL|UNKNOWN> — <f> FAIL, <u> UNKNOWN, <i> INFO
#
# Exit 0: PASS. 1: FAIL. 2: bad CLI arguments or invalid case definitions. 3: UNKNOWN with no FAIL.

module BaseTree
include(joinpath(@__DIR__, "base-tree.jl"))
end

# run-tests.jl puts the harness's Julia environment first in LOAD_PATH, where JSON is; a side
# appends it instead.
module RunTests
include(joinpath(@__DIR__, "run-tests.jl"))
end

using Dates: Dates
using JSON: JSON
using TOML: TOML

const SCRIPT = @__FILE__
const HARNESS_ENV = RunTests.HARNESS_ENV
const USAGE = "usage: hostile.jl <package> <base> <cases.jl> [--timeout <s>]"
const VALID_TYPES = (:Float32, :Float64, :BigFloat, :Int, :Dual)
const REQUIRED_CASE_KEYS = (:name, :args, :call, :range)
const ALLOWED_CASE_KEYS = (:name, :args, :call, :range, :omit)

"Validated specification of one hostile-input test case."
struct CaseSpec{FA, FC}
    name::String
    args::FA
    call::FC
    range::Tuple{Float64, Float64}
    omit::Dict{Symbol, String}
end

"How a side's process ended: its signal, its exit code, and whether the script killed it."
struct End
    signal::Int
    code::Int
    killed::Bool
end

"Unwrap nested `LoadError` wrappers around an exception."
function unwrap_exception(e)
    while e isa LoadError
        e = e.error
    end
    return e
end

"A single-line summary of `s`; appends the second non-empty line when the first ends with `:`."
function first_line(s::AbstractString)
    ls = split(s, '\n')
    l1 = strip(ls[1])
    if endswith(l1, ':') && length(ls) >= 2 && !isempty(strip(ls[2]))
        return string(l1, " ", strip(ls[2]))
    end
    return String(l1)
end

"Build a `git -C pkg` command with caller `GIT_*` environment variables stripped."
function git_cmd(pkg::AbstractString, args...)
    clean_env = filter(((k, _),) -> !startswith(k, "GIT_"), ENV)
    return setenv(`git -C $pkg $args`, clean_env)
end

"Run `f()` with all `GIT_*` environment variables temporarily unset."
function with_clean_git_env(f)
    unset = [k => nothing for k in keys(ENV) if startswith(k, "GIT_")]
    return isempty(unset) ? f() : withenv(f, unset...)
end

"""
Validate `<base>` as a commit ref of `pkg`, rejecting empty strings and leading dashes before
invoking git. Returns `nothing` when valid, or an error message string.
"""
function validate_base(pkg::AbstractString, base::AbstractString)
    isempty(base) && return "<base> is empty"
    startswith(base, "-") && return "<base> must not start with '-'"
    success(
        pipeline(
            git_cmd(pkg, "rev-parse", "--quiet", "--verify", "--end-of-options", base * "^{commit}");
            stdout = devnull,
            stderr = devnull,
        ),
    ) || return "<base> $base is no commit of $pkg"
    return nothing
end

"""
Parse CLI arguments as `(; pkg, base, cases, name, timeout)`, or return an error message string.
Every argument starting with `-` is treated as an option; `<base>` starting with `-` is refused
before git runs.
"""
function arguments(args)
    pos, timeout = String[], 600.0
    rest = collect(String, args)
    while !isempty(rest)
        a = popfirst!(rest)
        if a == "--timeout"
            t = isempty(rest) ? nothing : tryparse(Float64, popfirst!(rest))
            (t === nothing || !isfinite(t) || t <= 0) &&
                return "`--timeout` needs a positive finite number of seconds"
            timeout = t
        elseif startswith(a, "-")
            return "unknown option $a"
        else
            push!(pos, a)
        end
    end
    isempty(pos) && return "missing <package>"
    length(pos) == 1 && return "missing <base>"
    length(pos) == 2 && return "missing <cases.jl>"
    length(pos) > 3 && return "one <package>, one <base>, and one <cases.jl>, not $(join(pos, ", "))"
    isempty(pos[1]) && return "<package> is empty"
    isempty(pos[3]) && return "<cases.jl> is empty"
    raw_pkg = rstrip(normpath(abspath(expanduser(pos[1]))), '/')
    pkg = isempty(raw_pkg) ? "/" : String(raw_pkg)
    base = pos[2]
    cases = normpath(abspath(expanduser(pos[3])))
    isdir(pkg) || return "$pkg is not a directory"
    success(pipeline(git_cmd(pkg, "rev-parse", "--is-inside-work-tree"); stdout = devnull, stderr = devnull)) ||
        return "$pkg is not a git repository"
    project = joinpath(pkg, "Project.toml")
    isfile(project) || return "$pkg has no Project.toml"
    proj_toml = try
        TOML.parsefile(project)
    catch e
        return "cannot parse $project: $(first_line(sprint(showerror, e)))"
    end
    name = get(proj_toml, "name", nothing)
    name isa String && !isempty(name) || return "$project has no name"
    Base.isidentifier(name) || return "$project has invalid package name $(repr(name))"
    base_err = validate_base(pkg, base)
    base_err === nothing || return base_err
    isfile(cases) || return "<cases.jl> $cases does not exist"
    return (; pkg, base, cases, name, timeout)
end

"Parse and validate the optional `omit` mapping of a case; returns `Dict{Symbol, String}` or error string."
function validate_omit(name::AbstractString, omit)
    pairs_iter = if omit isa AbstractDict
        collect(omit)
    elseif omit isa NamedTuple
        collect(pairs(omit))
    elseif (omit isa AbstractVector || omit isa Tuple) && all(x -> x isa Pair, omit)
        collect(omit)
    else
        return "case $name: omit must map type tags to non-empty reason strings"
    end
    out = Dict{Symbol, String}()
    for (k, v) in pairs_iter
        k isa Symbol && k in VALID_TYPES ||
            return "case $name: unknown omit type tag $(repr(k)); expected one of $(join(VALID_TYPES, ", "))"
        haskey(out, k) && return "case $name: duplicate omit type tag :$k"
        v isa AbstractString && !isempty(strip(v)) ||
            return "case $name: omit reason for :$k must be a non-empty string"
        occursin(r"[\r\n]", v) && return "case $name: omit reason for :$k must not contain newlines"
        out[k] = String(strip(v))
    end
    return out
end

"Validate the raw result of `<cases.jl>`, returning a `Vector{CaseSpec}` or an error string."
function validate_cases(raw)
    raw isa AbstractVector || return "cases file must evaluate to a vector of NamedTuples, got $(typeof(raw))"
    seen = Set{String}()
    specs = CaseSpec[]
    for (idx, i) in enumerate(eachindex(raw))
        isassigned(raw, i) || return "case #$idx is undefined"
        c = raw[i]
        c isa NamedTuple || return "case #$idx must be a NamedTuple, got $(typeof(c))"
        ks = keys(c)
        for req in REQUIRED_CASE_KEYS
            req in ks || return "case #$idx is missing required field :$req"
        end
        for k in ks
            k in ALLOWED_CASE_KEYS || return "case #$idx has unknown field :$k"
        end
        c.name isa AbstractString && !isempty(strip(c.name)) ||
            return "case #$idx: name must be a non-empty string"
        occursin(r"[\r\n]", c.name) && return "case #$idx: name must not contain newlines"
        cname = String(c.name)
        cname in seen && return "duplicate case name $(repr(cname))"
        push!(seen, cname)
        c.args isa Function || return "case $cname: args must be a Function, got $(typeof(c.args))"
        c.call isa Function || return "case $cname: call must be a Function, got $(typeof(c.call))"
        r = c.range
        r isa Tuple && length(r) == 2 && r[1] isa Real && !(r[1] isa Bool) && r[2] isa Real && !(r[2] isa Bool) ||
            return "case $cname: range must be a Tuple{Real, Real}, got $(repr(r))"
        lo_raw, hi_raw = r[1], r[2]
        raw_ok = try
            isfinite(lo_raw) && isfinite(hi_raw) && lo_raw > 0 && lo_raw <= hi_raw
        catch e
            unwrap_exception(e) isa InterruptException && rethrow()
            return "case $cname: range $(repr(r)) cannot be ordered: $(first_line(sprint(showerror, e)))"
        end
        raw_ok || return "case $cname: range $(repr(r)) must satisfy finite 0 < lo <= hi"
        lo, hi = try
            Float64(lo_raw), Float64(hi_raw)
        catch e
            unwrap_exception(e) isa InterruptException && rethrow()
            return "case $cname: range $(repr(r)) cannot convert to Float64: $(first_line(sprint(showerror, e)))"
        end
        isfinite(lo) && isfinite(hi) && lo > 0 && lo <= hi ||
            return "case $cname: range $(repr(r)) must satisfy finite 0 < lo <= hi"
        bounds_ok = try
            lo_raw <= lo && hi <= hi_raw
        catch e
            unwrap_exception(e) isa InterruptException && rethrow()
            return "case $cname: range $(repr(r)) cannot compare converted Float64 bounds: $(first_line(sprint(showerror, e)))"
        end
        bounds_ok ||
            return "case $cname: range $(repr(r)) rounds outside [lo, hi] in Float64 (($lo, $hi))"
        omit_dict = if :omit in ks
            od = validate_omit(cname, c.omit)
            od isa String && return od
            od
        else
            Dict{Symbol, String}()
        end
        push!(specs, CaseSpec(cname, c.args, c.call, (lo, hi), omit_dict))
    end
    return specs
end

"The scales to run for `range = (lo, hi)`: `lo`, `1.0` when `lo <= 1 <= hi`, and `hi`, sorted and unique."
function scales_for_range(lo::Real, hi::Real)
    lo_f, hi_f = Float64(lo), Float64(hi)
    scales = Float64[lo_f]
    lo_f <= 1.0 <= hi_f && push!(scales, 1.0)
    push!(scales, hi_f)
    return sort!(unique!(scales))
end

"Whether every numeric scalar inside `x` (including Dual partials, arrays, tuples, namedtuples) is finite."
function numeric_finite(x, fd)
    if x isa Complex
        return numeric_finite(real(x), fd) && numeric_finite(imag(x), fd)
    elseif fd !== nothing && x isa fd.Dual
        val = isdefined(fd, :value) ? fd.value(x) : x.value
        numeric_finite(val, fd) || return false
        parts = isdefined(fd, :partials) ? fd.partials(x) : hasfield(typeof(x), :partials) ? x.partials : ()
        return all(p -> numeric_finite(p, fd), parts)
    elseif x isa Number
        return isfinite(x)
    elseif x isa AbstractArray
        for i in eachindex(x)
            isassigned(x, i) || continue
            numeric_finite(x[i], fd) || return false
        end
        return true
    elseif x isa Tuple
        return all(v -> numeric_finite(v, fd), x)
    elseif x isa NamedTuple
        return all(v -> numeric_finite(v, fd), values(x))
    else
        return true
    end
end

"Human-readable description of the expected element type for tag `tag`."
function expected_eltype_str(tag::Symbol)
    tag === :Float32 && return "Float32"
    tag === :Float64 && return "Float64"
    tag === :BigFloat && return "BigFloat"
    tag === :Dual && return "ForwardDiff.Dual"
    tag === :Int && return "concrete Number"
    return string(tag)
end

"Whether numeric element type `E` satisfies the contract for type tag `tag`."
function eltype_ok(E::Type, tag::Symbol, fd)
    tag === :Int && return isconcretetype(E) && E <: Number
    isconcretetype(E) || return false
    R = try
        real(E)
    catch
        return false
    end
    tag === :Float32 && return R === Float32
    tag === :Float64 && return R === Float64
    tag === :BigFloat && return R === BigFloat
    tag === :Dual && return fd !== nothing && R <: fd.Dual
    return false
end

"""
Return the first violating element type name in `x` against tag `tag`, or `nothing` when valid.
`Bool` and `AbstractArray{Bool}` are exempt.
"""
function first_eltype_violation(x, tag::Symbol, fd)
    if x isa Bool
        return nothing
    elseif x isa Number
        E = typeof(x)
        return eltype_ok(E, tag, fd) ? nothing : string(E)
    elseif x isa AbstractArray
        E = eltype(x)
        E === Bool && return nothing
        if E <: Number
            return eltype_ok(E, tag, fd) ? nothing : string(E)
        end
        for i in eachindex(x)
            isassigned(x, i) || continue
            bad = first_eltype_violation(x[i], tag, fd)
            bad === nothing || return bad
        end
        return nothing
    elseif x isa Tuple
        for v in x
            bad = first_eltype_violation(v, tag, fd)
            bad === nothing || return bad
        end
        return nothing
    elseif x isa NamedTuple
        for v in values(x)
            bad = first_eltype_violation(v, tag, fd)
            bad === nothing || return bad
        end
        return nothing
    else
        return nothing
    end
end

"Encode a Julia value into a JSON-safe tagged dictionary preserving exact precision and concrete types."
function encode_value(x, fd)
    t = string(typeof(x))
    if x isa Bool
        return Dict{String, Any}("kind" => "bool", "type" => t, "val" => x)
    elseif fd !== nothing && x isa fd.Dual
        val = isdefined(fd, :value) ? fd.value(x) : x.value
        parts = if isdefined(fd, :partials)
            collect(fd.partials(x))
        elseif hasfield(typeof(x), :partials)
            collect(x.partials)
        else
            Float64[]
        end
        return Dict{String, Any}(
            "kind" => "dual",
            "type" => t,
            "value" => encode_value(val, fd),
            "partials" => [encode_value(p, fd) for p in parts],
        )
    elseif x isa Complex
        return Dict{String, Any}(
            "kind" => "complex",
            "type" => t,
            "re" => encode_value(real(x), fd),
            "im" => encode_value(imag(x), fd),
        )
    elseif x isa Integer
        return Dict{String, Any}("kind" => "int", "type" => t, "val" => string(x))
    elseif x isa Real
        f = isfinite(x)
        if x isa BigFloat
            s = f ? string(x) : (isnan(x) ? "NaN" : x > 0 ? "Inf" : "-Inf")
            return Dict{String, Any}("kind" => "real", "type" => t, "val" => s, "finite" => f, "prec" => precision(x))
        end
        s = if f
            try
                string(BigFloat(x))
            catch
                try
                    string(Float64(x))
                catch
                    return Dict{String, Any}("kind" => "other", "type" => t, "repr" => repr(x))
                end
            end
        else
            isnan(x) ? "NaN" : x > 0 ? "Inf" : "-Inf"
        end
        return Dict{String, Any}("kind" => "real", "type" => t, "val" => s, "finite" => f)
    elseif x isa AbstractArray
        elems = Dict{String, Any}[]
        sizehint!(elems, length(x))
        for i in eachindex(x)
            push!(
                elems,
                isassigned(x, i) ? encode_value(x[i], fd) :
                Dict{String, Any}("kind" => "other", "type" => "Undef", "repr" => "#undef"),
            )
        end
        return Dict{String, Any}("kind" => "array", "type" => t, "size" => collect(Int, size(x)), "elems" => elems)
    elseif x isa Tuple
        return Dict{String, Any}(
            "kind" => "tuple",
            "type" => t,
            "elems" => [encode_value(v, fd) for v in x],
        )
    elseif x isa NamedTuple
        return Dict{String, Any}(
            "kind" => "namedtuple",
            "type" => t,
            "keys" => [string(k) for k in keys(x)],
            "elems" => [encode_value(v, fd) for v in values(x)],
        )
    else
        return Dict{String, Any}("kind" => "other", "type" => t, "repr" => repr(x))
    end
end

"""
Compare two encoded values `b` (base) and `h` (head) at tolerance `8 * eps_big * max(1, |b|, |h|)`.
Returns `(:same, "")`, `(:type_diff, detail)`, `(:value_diff, detail)`, or `(:diff, detail)`.
"""
function values_close(b, h, eps_big::BigFloat)
    b["type"] == h["type"] || return (:type_diff, "base $(b["type"]), head $(h["type"])")
    b["kind"] == h["kind"] || return (:diff, "base $(b["kind"]), head $(h["kind"])")
    kind = b["kind"]
    if kind == "bool"
        return b["val"] == h["val"] ? (:same, "") : (:value_diff, "base $(b["val"]), head $(h["val"])")
    elseif kind == "int"
        bv, hv = parse(BigInt, b["val"]), parse(BigInt, h["val"])
        return bv == hv ? (:same, "") : (:value_diff, "base $(b["val"]), head $(h["val"])")
    elseif kind == "real"
        if !b["finite"] || !h["finite"]
            return b["val"] == h["val"] ? (:same, "") : (:value_diff, "base $(b["val"]), head $(h["val"])")
        end
        prec = max(precision(BigFloat), Int(get(b, "prec", 0)), Int(get(h, "prec", 0)), precision(eps_big))
        close = setprecision(BigFloat, prec) do
            bv, hv = parse(BigFloat, b["val"]), parse(BigFloat, h["val"])
            tol = 8 * eps_big * max(one(BigFloat), abs(bv), abs(hv))
            abs(bv - hv) <= tol
        end
        return close ? (:same, "") : (:value_diff, "base $(b["val"]), head $(h["val"])")
    elseif kind == "complex"
        bre, bim = b["re"], b["im"]
        hre, him = h["re"], h["im"]
        if bre["kind"] == "real" && bim["kind"] == "real" && hre["kind"] == "real" && him["kind"] == "real" &&
           bre["finite"] && bim["finite"] && hre["finite"] && him["finite"]
            prec = max(
                precision(BigFloat),
                Int(get(bre, "prec", 0)),
                Int(get(bim, "prec", 0)),
                Int(get(hre, "prec", 0)),
                Int(get(him, "prec", 0)),
                precision(eps_big),
            )
            close = setprecision(BigFloat, prec) do
                br, bi = parse(BigFloat, bre["val"]), parse(BigFloat, bim["val"])
                hr, hi = parse(BigFloat, hre["val"]), parse(BigFloat, him["val"])
                d = hypot(br - hr, bi - hi)
                tol = 8 * eps_big * max(one(BigFloat), hypot(br, bi), hypot(hr, hi))
                d <= tol
            end
            return close ? (:same, "") :
                   (:value_diff, "base ($(bre["val"]), $(bim["val"])), head ($(hre["val"]), $(him["val"]))")
        end
        r_status, r_det = values_close(bre, hre, eps_big)
        r_status === :same || return (r_status, "real part: $r_det")
        i_status, i_det = values_close(bim, him, eps_big)
        i_status === :same || return (i_status, "imag part: $i_det")
        return (:same, "")
    elseif kind == "dual"
        v_status, v_det = values_close(b["value"], h["value"], eps_big)
        v_status === :same || return (v_status, "primal: $v_det")
        bp, hp = b["partials"], h["partials"]
        length(bp) == length(hp) || return (:value_diff, "partials length $(length(bp)) vs $(length(hp))")
        for (i, (bi, hi)) in enumerate(zip(bp, hp))
            p_status, p_det = values_close(bi, hi, eps_big)
            p_status === :same || return (p_status, "partial $i: $p_det")
        end
        return (:same, "")
    elseif kind == "array"
        b["size"] == h["size"] || return (:value_diff, "size $(b["size"]) vs $(h["size"])")
        for (i, (bi, hi)) in enumerate(zip(b["elems"], h["elems"]))
            e_status, e_det = values_close(bi, hi, eps_big)
            e_status === :same || return (e_status, "element $i: $e_det")
        end
        return (:same, "")
    elseif kind == "tuple"
        length(b["elems"]) == length(h["elems"]) ||
            return (:value_diff, "tuple length $(length(b["elems"])) vs $(length(h["elems"]))")
        for (i, (bi, hi)) in enumerate(zip(b["elems"], h["elems"]))
            e_status, e_det = values_close(bi, hi, eps_big)
            e_status === :same || return (e_status, "element $i: $e_det")
        end
        return (:same, "")
    elseif kind == "namedtuple"
        for (k, bi, hi) in zip(b["keys"], b["elems"], h["elems"])
            e_status, e_det = values_close(bi, hi, eps_big)
            e_status === :same || return (e_status, "field $k: $e_det")
        end
        return (:same, "")
    else
        return b["repr"] == h["repr"] ? (:same, "") : (:value_diff, "base $(b["repr"]), head $(h["repr"])")
    end
end

"""
Load `ForwardDiff` from the active test environment when declared; returns `(mod, nothing)` on
success, `(nothing, nothing)` when `ForwardDiff` is absent from the test environment, or
`(nothing, error_message)` when `ForwardDiff` is declared but fails to load.
"""
function load_forwarddiff()
    Base.identify_package("ForwardDiff") === nothing && return (nothing, nothing)
    try
        fd = Base.require(Main, :ForwardDiff)
        isdefined(fd, :Dual) || return (nothing, "ForwardDiff does not define Dual")
        return (fd, nothing)
    catch e
        ue = unwrap_exception(e)
        ue isa InterruptException && rethrow()
        return (nothing, first_line(sprint(showerror, ue)))
    end
end

"Execute every validated case across all supplied element types and scales on one side."
function run_side_cases(cases, fd)
    type_map = Dict{Symbol, Any}(
        :Float32 => Float32,
        :Float64 => Float64,
        :BigFloat => BigFloat,
        :Int => Int,
    )
    if fd !== nothing
        type_map[:Dual] = fd.Dual{Nothing, Float64, 1}
    end
    case_meta = Dict{String, Any}[]
    results = Dict{String, Any}[]
    for c in cases
        scales = scales_for_range(c.range[1], c.range[2])
        push!(
            case_meta,
            Dict{String, Any}(
                "name" => c.name,
                "range" => [c.range[1], c.range[2]],
                "scales" => scales,
                "omit" => Dict(string(k) => v for (k, v) in c.omit),
            ),
        )
        for tag in VALID_TYPES
            haskey(c.omit, tag) && continue
            tag === :Dual && fd === nothing && continue
            T = type_map[tag]
            for scale in scales
                args_val = try
                    c.args(T, scale)
                catch e
                    unwrap_exception(e) isa InterruptException && rethrow()
                    push!(
                        results,
                        Dict{String, Any}(
                            "case" => c.name,
                            "type" => string(tag),
                            "scale" => scale,
                            "status" => "args_error",
                            "error" => first_line(sprint(showerror, unwrap_exception(e))),
                        ),
                    )
                    continue
                end
                if !(args_val isa Tuple)
                    push!(
                        results,
                        Dict{String, Any}(
                            "case" => c.name,
                            "type" => string(tag),
                            "scale" => scale,
                            "status" => "args_error",
                            "error" => "args did not return a Tuple, got $(typeof(args_val))",
                        ),
                    )
                    continue
                end
                in_finite = numeric_finite(args_val, fd)
                res = try
                    c.call(args_val...)
                catch e
                    unwrap_exception(e) isa InterruptException && rethrow()
                    push!(
                        results,
                        Dict{String, Any}(
                            "case" => c.name,
                            "type" => string(tag),
                            "scale" => scale,
                            "status" => "error",
                            "input_finite" => in_finite,
                            "error" => first_line(sprint(showerror, unwrap_exception(e))),
                        ),
                    )
                    continue
                end
                push!(
                    results,
                    Dict{String, Any}(
                        "case" => c.name,
                        "type" => string(tag),
                        "scale" => scale,
                        "status" => "ok",
                        "input_finite" => in_finite,
                        "output_finite" => numeric_finite(res, fd),
                        "bad_eltype" => first_eltype_violation(res, tag, fd),
                        "expected_eltype" => expected_eltype_str(tag),
                        "value" => encode_value(res, fd),
                    ),
                )
            end
        end
    end
    return (; case_meta, results)
end

"Write `d` as JSON into `path` atomically."
function write_json(path, d)
    write(path * ".part", JSON.json(d))
    mv(path * ".part", path; force = true)
end

"""
The work of one side, in its own process after `TestEnv.activate()`: load the package, evaluate and
validate `<cases.jl>` in a fresh module, execute all cases, and write `<rundir>/<s>.json`.
"""
function side(s, rundir, name, cases_path, manifest)
    try
        Base.require(Main, Symbol(name))
    catch e
        unwrap_exception(e) isa InterruptException && rethrow()
        write(joinpath(rundir, "$s.error"), "load\n", sprint(showerror, unwrap_exception(e)))
        return 11
    end
    mod = Core.eval(Main, :(module $(gensym(:HostileCases)) end))
    try
        Core.eval(mod, :(using $(Symbol(name))))
    catch e
        unwrap_exception(e) isa InterruptException && rethrow()
        write(joinpath(rundir, "$s.error"), "load\n", sprint(showerror, unwrap_exception(e)))
        return 11
    end
    raw = try
        Base.invokelatest(Base.include, mod, cases_path)
    catch e
        unwrap_exception(e) isa InterruptException && rethrow()
        write(joinpath(rundir, "$s.error"), "cases_load\n", sprint(showerror, unwrap_exception(e)))
        return 12
    end
    cases = try
        Base.invokelatest(validate_cases, raw)
    catch e
        ue = unwrap_exception(e)
        ue isa InterruptException && rethrow()
        write(joinpath(rundir, "$s.error"), "cases_invalid\n", first_line(sprint(showerror, ue)))
        return 12
    end
    if cases isa String
        write(joinpath(rundir, "$s.error"), "cases_invalid\n", cases)
        return 12
    end
    log_path = joinpath(rundir, "$s.log")
    log_offset = isfile(log_path) ? filesize(log_path) : 0
    fd, fd_err = load_forwarddiff()
    if fd_err !== nothing
        flush(stdout)
        flush(stderr)
        fd_err = error_line_after(log_path, log_offset, fd_err)
    end
    run_out = Base.invokelatest(run_side_cases, cases, fd)
    d = Dict{String, Any}(
        "package" => name,
        "side" => s,
        "julia" => string(VERSION),
        "manifest" => manifest,
        "forwarddiff" => fd !== nothing,
        "forwarddiff_error" => fd_err,
        "bigfloat_prec" => precision(BigFloat),
        "bigfloat_eps" => string(eps(BigFloat)),
        "cases" => run_out.case_meta,
        "results" => run_out.results,
    )
    write_json(joinpath(rundir, "$s.json"), d)
    return 0
end

"The driver script for a side subprocess: harness env last in LOAD_PATH, `TestEnv.activate()`, then `side`."
driver(s, rundir, tree, name, cases_path) = """
    $(repr(HARNESS_ENV)) in LOAD_PATH || push!(LOAD_PATH, $(repr(HARNESS_ENV)))
    manifest = isfile($(repr(joinpath(tree, "Manifest.toml"))))
    using TestEnv
    try
        TestEnv.activate()
    catch e
        write($(repr(joinpath(rundir, "$s.error"))), "resolve\\n", sprint(showerror, e))
        exit(10)
    end
    try
        @eval module HostileRunner
            include($(repr(SCRIPT)))
        end
    catch e
        ue = e
        while ue isa LoadError
            ue = ue.error
        end
        ue isa InterruptException && rethrow()
        write($(repr(joinpath(rundir, "$s.error"))), "load\\n", sprint(showerror, ue))
        exit(11)
    end
    exit(Base.invokelatest(HostileRunner.side, $(repr(s)), $(repr(rundir)), $(repr(name)), $(repr(cases_path)), manifest))
    """

const ACTIVE_GROUPS = Int[]
const CLEANUP_DIRS = String[]
const CLEANUP_RUNNING = Ref(false)
const STOP_SIGNAL = Ref{Cint}(0)

"Send `sig` to the process group `group`; returns 0 when the group exists."
signal_group(group::Integer, sig::Integer) = ccall(:kill, Cint, (Cint, Cint), -Cint(group), Cint(sig))

"Send SIGTERM to all `groups`, wait up to `grace` seconds, then send SIGKILL to any still alive."
function terminate_groups!(groups; grace::Real = 2.0, non_yielding::Bool = false)
    alive = [g for g in groups if signal_group(g, 0) == 0]
    isempty(alive) && return nothing
    for g in alive
        signal_group(g, Base.SIGTERM)
    end
    t0 = time_ns()
    while any(g -> signal_group(g, 0) == 0, alive) && (time_ns() - t0) * 1e-9 < grace
        non_yielding ? Libc.systemsleep(0.05) : sleep(0.05)
    end
    for g in alive
        signal_group(g, 0) == 0 && signal_group(g, Base.SIGKILL)
    end
    return nothing
end

"Send SIGTERM to process group `group`, wait up to `grace` seconds, then send SIGKILL if still alive."
terminate_group(group::Integer; grace::Real = 2.0) = terminate_groups!((group,); grace)

"Stop active child process groups and remove scratch copies (invoked from `atexit`, including on `SIGTERM`)."
function cleanup_active!()
    CLEANUP_RUNNING[] && return nothing
    CLEANUP_RUNNING[] = true
    try
        groups = copy(ACTIVE_GROUPS)
        empty!(ACTIVE_GROUPS)
        terminate_groups!(groups; non_yielding = true)
        dirs = copy(CLEANUP_DIRS)
        empty!(CLEANUP_DIRS)
        for d in dirs
            rm(d; recursive = true, force = true)
        end
    finally
        CLEANUP_RUNNING[] = false
    end
    return nothing
end

function _on_stop_signal(::Ptr{Cvoid}, signum::Cint)::Cvoid
    STOP_SIGNAL[] == 0 && (STOP_SIGNAL[] = signum)
    return nothing
end

function _on_uv_close(handle::Ptr{Cvoid})::Cvoid
    Libc.free(handle)
    return nothing
end

"Install a libuv signal watcher for `SIGHUP` on Unix; returns the handle or `C_NULL`."
function start_sighup_handler()
    Sys.isunix() || return C_NULL
    sz = ccall(:uv_handle_size, Csize_t, (Cint,), Cint(Base.UV_SIGNAL))
    h = Libc.malloc(sz)
    if ccall(:uv_signal_init, Cint, (Ptr{Cvoid}, Ptr{Cvoid}), Base.eventloop(), h) != 0
        Libc.free(h)
        return C_NULL
    end
    cb = @cfunction(_on_stop_signal, Cvoid, (Ptr{Cvoid}, Cint))
    if ccall(:uv_signal_start, Cint, (Ptr{Cvoid}, Ptr{Cvoid}, Cint), h, cb, Cint(Base.SIGHUP)) != 0
        ccall(:uv_close, Cvoid, (Ptr{Cvoid}, Ptr{Cvoid}), h, @cfunction(_on_uv_close, Cvoid, (Ptr{Cvoid},)))
        return C_NULL
    end
    ccall(:uv_unref, Cvoid, (Ptr{Cvoid},), h)
    return h
end

"Stop and close the `SIGHUP` libuv signal watcher."
function stop_sighup_handler(h::Ptr{Cvoid})
    h == C_NULL && return nothing
    ccall(:uv_signal_stop, Cint, (Ptr{Cvoid},), h)
    ccall(:uv_close, Cvoid, (Ptr{Cvoid}, Ptr{Cvoid}), h, @cfunction(_on_uv_close, Cvoid, (Ptr{Cvoid},)))
    return nothing
end

"Wait for both side processes up to `timeout` seconds, terminating any group that exceeds the limit."
function wait_sides!(
    ends,
    procs,
    groups,
    timeout;
    clock = () -> time_ns() * 1e-9,
    poll::Real = 0.05,
    terminate! = terminate_group,
)
    t0 = clock()
    while !all(s -> haskey(ends, s), keys(procs))
        STOP_SIGNAL[] != 0 && break
        for (s, p) in procs
            haskey(ends, s) && continue
            running = process_running(p)
            if running
                clock() - t0 > timeout || continue
                terminate!(groups[s])
            end
            wait(p)
            !running && signal_group(groups[s], 0) == 0 && terminate!(groups[s])
            ends[s] = End(p.termsignal, p.exitcode, running)
        end
        all(s -> haskey(ends, s), keys(procs)) || sleep(poll)
    end
    return ends
end

"Reap exited side leaders, terminate every recorded process group (including orphans), and clear `ACTIVE_GROUPS`."
function cleanup_sides!(procs, groups)
    for (_, p) in procs
        if !process_running(p)
            try
                wait(p)
            catch
            end
        end
    end
    terminate_groups!(collect(values(groups)))
    for (s, p) in procs
        try
            wait(p)
        catch
        end
        haskey(groups, s) && filter!(!=(groups[s]), ACTIVE_GROUPS)
    end
    return nothing
end

"""
Run base and head side by side in separate process groups (`detach = true`), forwarding SIGTERM
(and SIGKILL after grace) to any still-running group on timeout, interrupt, signal, or exit, and
reaping every child process before returning.
"""
function run_sides(rundir, trees, name, cases_path, timeout)
    logs = Dict(s => open(joinpath(rundir, "$s.log"), "w") for s in keys(trees))
    procs = Dict{String, Base.Process}()
    groups = Dict{String, Int}()
    ends = Dict{String, End}()
    try
        for s in ("base", "head")
            STOP_SIGNAL[] != 0 && break
            drv = joinpath(rundir, "$s-driver.jl")
            write(drv, driver(s, rundir, trees[s], name, cases_path))
            cmd = Cmd(`$(Base.julia_cmd()) --startup-file=no --color=no --project=$(trees[s]) $drv`; detach = true)
            p = run(pipeline(ignorestatus(cmd); stdout = logs[s], stderr = logs[s]); wait = false)
            g = getpid(p)
            groups[s] = g
            procs[s] = p
            push!(ACTIVE_GROUPS, g)
        end
        wait_sides!(ends, procs, groups, timeout)
    finally
        cleanup_sides!(procs, groups)
        foreach(close, values(logs))
    end
    return ends
end

"The first `ERROR:` line of `log` written after byte `offset`, else the first line of `msg`."
function error_line_after(log, offset::Integer, msg)
    if isfile(log) && filesize(log) > offset
        txt = open(log) do io
            seek(io, offset)
            read(io, String)
        end
        m = match(r"^ERROR: (.+)$"m, txt)
        m === nothing || return String(m[1])
    end
    return first_line(msg)
end

"The first `ERROR:` line of a side's log, else the first line of `msg`."
error_line(log, msg) = error_line_after(log, 0, msg)

"Tolerance unit `eps(real(T))` in `BigFloat` for type tag `tag`."
function tag_eps(tag::Symbol, big_eps::BigFloat)
    tag === :Float32 && return BigFloat(eps(Float32))
    tag === :Float64 && return BigFloat(eps(Float64))
    tag === :BigFloat && return big_eps
    tag === :Dual && return BigFloat(eps(Float64))
    tag === :Int && return BigFloat(eps(Float64))
    return BigFloat(eps(Float64))
end

"Minimum `BigFloat` precision matching `eps_str` and optional `hint`, at least `precision(BigFloat)`."
function bigfloat_precision_for(eps_str::AbstractString, hint::Integer = 0)
    base_eps = parse(BigFloat, eps_str)
    derived = isfinite(base_eps) && base_eps > 0 ? 1 - exponent(base_eps) : precision(BigFloat)
    return max(precision(BigFloat), Int(hint), derived)
end

"Compare base (`b`, or `nothing` when unavailable) and head (`h`) JSON records and return `FAIL:` and `INFO:` output lines."
function compare(b, h)
    out = String[]
    eps_str = get(h, "bigfloat_eps", string(eps(BigFloat)))
    hint = b === nothing ? Int(get(h, "bigfloat_prec", 0)) :
        max(Int(get(b, "bigfloat_prec", 0)), Int(get(h, "bigfloat_prec", 0)))
    big_prec = bigfloat_precision_for(eps_str, hint)
    big_eps = setprecision(BigFloat, big_prec) do
        parse(BigFloat, eps_str)
    end
    for c in h["cases"]
        omit = get(c, "omit", Dict{String, Any}())
        for tag in VALID_TYPES
            ts = string(tag)
            haskey(omit, ts) && push!(out, "INFO: omitted: $(c["name"]) [T=$ts]: $(omit[ts])")
        end
    end
    h_fd = get(h, "forwarddiff", false)
    h_fd_err = get(h, "forwarddiff_error", nothing)
    if b === nothing
        if !h_fd
            if h_fd_err !== nothing
                push!(out, "INFO: ForwardDiff failed to load on head: $h_fd_err; skipping :Dual")
            else
                push!(out, "INFO: ForwardDiff is not available in the test environment; skipping :Dual")
            end
        end
    else
        b_fd = get(b, "forwarddiff", false)
        b_fd_err = get(b, "forwarddiff_error", nothing)
        if !b_fd && !h_fd
            if b_fd_err === nothing && h_fd_err === nothing
                push!(out, "INFO: ForwardDiff is not available in the test environment; skipping :Dual")
            elseif b_fd_err !== nothing && h_fd_err !== nothing && b_fd_err == h_fd_err
                push!(out, "INFO: ForwardDiff failed to load in the test environment: $h_fd_err; skipping :Dual")
            elseif b_fd_err !== nothing && h_fd_err !== nothing
                push!(out, "INFO: ForwardDiff failed to load on base: $b_fd_err; skipping :Dual")
                push!(out, "INFO: ForwardDiff failed to load on head: $h_fd_err; skipping :Dual")
            elseif b_fd_err !== nothing
                push!(
                    out,
                    "INFO: ForwardDiff failed to load on base: $b_fd_err; not available on head; skipping :Dual",
                )
            else
                push!(out, "INFO: ForwardDiff failed to load on head: $h_fd_err; skipping :Dual")
            end
        elseif !b_fd && h_fd
            if b_fd_err !== nothing
                push!(out, "INFO: ForwardDiff failed to load on base: $b_fd_err; running :Dual on head only")
            else
                push!(out, "INFO: ForwardDiff is not available on base; running :Dual on head only")
            end
        elseif b_fd && !h_fd
            if h_fd_err !== nothing
                push!(out, "INFO: ForwardDiff failed to load on head: $h_fd_err; skipping :Dual")
            else
                push!(out, "INFO: ForwardDiff is not available on head; skipping :Dual")
            end
        end
    end

    index_results(d) = Dict((r["case"], r["type"], Float64(r["scale"])) => r for r in d["results"])
    bmap = b === nothing ? Dict{Tuple{String, String, Float64}, Any}() : index_results(b)
    hmap = index_results(h)
    for c in h["cases"]
        cname = c["name"]
        omit = get(c, "omit", Dict{String, Any}())
        for tag in VALID_TYPES
            ts = string(tag)
            haskey(omit, ts) && continue
            tag === :Dual && !h_fd && continue
            eps_big = tag_eps(tag, big_eps)
            for raw_scale in c["scales"]
                scale = Float64(raw_scale)
                key = (cname, ts, scale)
                hr = get(hmap, key, nothing)
                hr === nothing && continue
                br = get(bmap, key, nothing)
                loc = "$cname [T=$ts, scale=$scale]"
                hstat = hr["status"]
                if hstat == "args_error"
                    if br !== nothing && br["status"] == "args_error"
                        push!(out, "INFO: args error on both sides: $loc: $(hr["error"])")
                    elseif br !== nothing && br["status"] == "ok"
                        push!(out, "FAIL: head threw where base returned: $loc: args error: $(hr["error"])")
                    else
                        push!(out, "INFO: args error on head: $loc: $(hr["error"])")
                    end
                elseif hstat == "error"
                    if br !== nothing && br["status"] == "ok"
                        push!(out, "FAIL: head threw where base returned: $loc: $(hr["error"])")
                    elseif br !== nothing && br["status"] == "error"
                        push!(out, "INFO: both sides threw: $loc: base=$(br["error"]); head=$(hr["error"])")
                    else
                        push!(out, "INFO: head threw: $loc: $(hr["error"])")
                    end
                else
                    head_failed = false
                    if hr["input_finite"] && !hr["output_finite"]
                        push!(out, "FAIL: non-finite result: $loc")
                        head_failed = true
                    end
                    if hr["bad_eltype"] !== nothing
                        got_e, exp_e = hr["bad_eltype"], hr["expected_eltype"]
                        push!(out, "FAIL: wrong element type: $loc: got $got_e, expected $exp_e")
                        head_failed = true
                    end
                    if !head_failed && br !== nothing
                        bstat = br["status"]
                        if bstat == "error"
                            push!(out, "INFO: base threw where head returned: $loc: $(br["error"])")
                        elseif bstat == "args_error"
                            push!(out, "INFO: args error on base where head returned: $loc: $(br["error"])")
                        else
                            cmp, detail = values_close(br["value"], hr["value"], eps_big)
                            if cmp === :type_diff
                                push!(out, "INFO: concrete type changed: $loc: $detail")
                            elseif cmp !== :same
                                push!(out, "INFO: value changed: $loc: $detail")
                            end
                        end
                    end
                end
            end
        end
    end
    return out
end

"""
Analyse the outputs left by both sides in `rundir` and return `(lines, status, stderr_msg)`.
`status` is 0 (PASS), 1 (FAIL), 2 (invalid case definitions), or 3 (UNKNOWN).
"""
function analyse(rundir, ends; timeout)
    out, data, decisive = String[], Dict{String, Any}(), false
    case_invalid = Dict{String, String}()
    case_load = Dict{String, String}()
    for s in ("base", "head")
        haskey(ends, s) || continue
        e = ends[s]
        json = joinpath(rundir, "$s.json")
        err = joinpath(rundir, "$s.error")
        log = joinpath(rundir, "$s.log")
        if e.signal != 0 || (e.killed && !isfile(json))
            push!(
                out,
                e.killed ? "UNKNOWN: $s timed out after $timeout s" : "UNKNOWN: $s ended by signal $(e.signal)",
                "log: $log",
            )
            decisive = true
            if isfile(json)
                try
                    data[s] = JSON.parsefile(json)
                catch ex
                    unwrap_exception(ex) isa InterruptException && rethrow()
                end
            end
        elseif isfile(err)
            stage, msg = split(read(err, String), '\n'; limit = 2)
            if stage == "resolve"
                push!(out, "UNKNOWN: $s does not resolve: $(first_line(msg))", "log: $log")
                decisive = true
            elseif stage == "cases_invalid"
                case_invalid[s] = first_line(msg)
            elseif stage == "cases_load"
                case_load[s] = first_line(msg)
            elseif s == "head"
                push!(out, "FAIL: the head does not load: $(error_line(log, msg))", "log: $log")
            else
                push!(out, "UNKNOWN: the base does not load: $(error_line(log, msg))", "log: $log")
                decisive = true
            end
        elseif !isfile(json)
            push!(out, "UNKNOWN: $s gave no result, exit code $(e.code)", "log: $log")
            decisive = true
        else
            data[s] = JSON.parsefile(json)
        end
    end
    if !isempty(case_invalid)
        msg = get(case_invalid, "head", first(values(case_invalid)))
        return String[], 2, msg
    end
    if haskey(case_load, "head")
        return String[], 2, "cannot load cases file: $(case_load["head"])"
    end
    if haskey(case_load, "base")
        push!(
            out,
            "UNKNOWN: base could not load cases file: $(case_load["base"])",
            "log: $(joinpath(rundir, "base.log"))",
        )
        decisive = true
    end
    if haskey(data, "base") && haskey(data, "head")
        pushfirst!(out, "json: $(joinpath(rundir, "base.json")) $(joinpath(rundir, "head.json"))")
        append!(out, compare(data["base"], data["head"]))
    elseif haskey(data, "head")
        pushfirst!(out, "json: $(joinpath(rundir, "head.json"))")
        append!(out, compare(nothing, data["head"]))
    end
    f, u, i = (count(startswith(p), out) for p in ("FAIL: ", "UNKNOWN: ", "INFO: "))
    status = f > 0 ? 1 : decisive ? 3 : 0
    push!(out, "Verdict: $(status == 0 ? "PASS" : status == 1 ? "FAIL" : "UNKNOWN") — $f FAIL, $u UNKNOWN, $i INFO")
    return out, status, nothing
end

"The names under `[deps]` of `project` whose UUID is the `uuid` of no entry of `manifest`, sorted."
function lacking(manifest, project)
    have = Set(e["uuid"] for es in values(get(TOML.parsefile(manifest), "deps", Dict())) for e in es)
    return sort!([n for (n, u) in get(TOML.parsefile(project), "deps", Dict()) if !(u in have)])
end

"Normalize a relative dependency path `p` against `src_dir` when it leaves `pkg` or is absent in `dest_dir`."
function relocate_path(
    p,
    src_dir::AbstractString,
    dest_dir::AbstractString,
    norm_pkg::AbstractString,
    pkg_prefix::AbstractString,
)
    p isa AbstractString && !isempty(p) && !isabspath(p) || return nothing
    resolved = normpath(abspath(joinpath(src_dir, p)))
    in_pkg = resolved == norm_pkg || startswith(resolved, pkg_prefix)
    (!in_pkg || !ispath(joinpath(dest_dir, p))) && return resolved
    return nothing
end

"Write `data` as TOML to `dest` when `changed`, or copy `src` to `dest` when distinct; never writes through a symlink."
function write_relocated_toml(src::AbstractString, dest::AbstractString, data, changed::Bool)
    if changed
        rm(dest; force = true)
        open(dest, "w") do io
            TOML.print(io, data)
        end
    elseif normpath(abspath(src)) != normpath(abspath(dest))
        rm(dest; force = true)
        cp(src, dest; force = true, follow_symlinks = true)
    end
    return changed
end

"""
Copy `src` (a `Manifest.toml` of `pkg`) to `dest`, rewriting any relative `deps.*.path` entry that
leaves `pkg` or does not point to an existing path inside `dirname(dest)` to an absolute path
resolved against `src_dir` (default `pkg`). Unlinks any symlink at `dest` before writing.
Returns whether any path was rewritten.
"""
function relocate_manifest(
    src::AbstractString,
    dest::AbstractString,
    pkg::AbstractString;
    src_dir::AbstractString = pkg,
)
    data = TOML.parsefile(src)
    changed = false
    raw_pkg = rstrip(normpath(abspath(pkg)), '/')
    norm_pkg = isempty(raw_pkg) ? "/" : String(raw_pkg)
    pkg_prefix = norm_pkg == "/" ? "/" : norm_pkg * "/"
    dest_dir = dirname(abspath(dest))
    deps = get(data, "deps", nothing)
    if deps isa AbstractDict
        for es in values(deps)
            es isa AbstractVector || continue
            for e in es
                e isa AbstractDict || continue
                newp = relocate_path(get(e, "path", nothing), src_dir, dest_dir, norm_pkg, pkg_prefix)
                if newp !== nothing
                    e["path"] = newp
                    changed = true
                end
            end
        end
    end
    return write_relocated_toml(src, dest, data, changed)
end

"""
Rewrite any external or missing relative `[sources].*.path` entry in project file `src` to an
absolute path resolved against `src_dir` (default `pkg`) and write to `dest`. Unlinks any symlink
at `dest` before writing. Returns whether any path was rewritten.
"""
function relocate_project_sources(
    src::AbstractString,
    dest::AbstractString,
    pkg::AbstractString;
    src_dir::AbstractString = pkg,
)
    data = TOML.parsefile(src)
    changed = false
    raw_pkg = rstrip(normpath(abspath(pkg)), '/')
    norm_pkg = isempty(raw_pkg) ? "/" : String(raw_pkg)
    pkg_prefix = norm_pkg == "/" ? "/" : norm_pkg * "/"
    dest_dir = dirname(abspath(dest))
    sources = get(data, "sources", nothing)
    if sources isa AbstractDict
        for e in values(sources)
            e isa AbstractDict || continue
            newp = relocate_path(get(e, "path", nothing), src_dir, dest_dir, norm_pkg, pkg_prefix)
            if newp !== nothing
                e["path"] = newp
                changed = true
            end
        end
    end
    return write_relocated_toml(src, dest, data, changed)
end

"Relocate external or missing relative dependency paths in project `[sources]` and manifests of a copied `tree`."
function relocate_tree_paths(tree::AbstractString, pkg::AbstractString)
    for rel in ("Project.toml", joinpath("test", "Project.toml"))
        p = joinpath(tree, rel)
        isfile(p) || continue
        try
            relocate_project_sources(p, p, pkg; src_dir = dirname(joinpath(pkg, rel)))
        catch e
            e isa TOML.ParserError || rethrow()
        end
    end
    for rel in ("Manifest.toml", joinpath("test", "Manifest.toml"))
        p = joinpath(tree, rel)
        isfile(p) || continue
        try
            relocate_manifest(p, p, pkg; src_dir = dirname(joinpath(pkg, rel)))
        catch e
            e isa TOML.ParserError || rethrow()
        end
    end
    return nothing
end

function main(args)
    a = arguments(args)
    if a isa String
        println(stderr, "hostile.jl: ", a)
        println(stderr, USAGE)
        return 2
    end
    (; pkg, base, cases, name, timeout) = a
    sha = readchomp(git_cmd(pkg, "rev-parse", "--short", "--end-of-options", base * "^{commit}"))
    stamp = Dates.format(Dates.now(), "yyyymmdd-HHMMSS")
    runs_root = mkpath(expanduser("~/Research/.scratch/hostile"))
    rundir = mktempdir(runs_root; prefix = "$name-$stamp-$(getpid())-", cleanup = false)
    println("$name: $pkg against $base at $sha, Julia $VERSION, run directory $rundir")
    flush(stdout)
    basetree, headcopy = joinpath(rundir, "$name-base-$sha"), joinpath(rundir, "$name-head")
    push!(CLEANUP_DIRS, basetree, headcopy)
    try
        with_clean_git_env() do
            BaseTree.base_tree(pkg, base, basetree)
        end
        STOP_SIGNAL[] != 0 && return 128 + Int(STOP_SIGNAL[])
        head = pkg
        foreign = RunTests.foreign_manifests(pkg)
        manifests = filter(m -> isfile(joinpath(pkg, m)), ["Manifest.toml", "test/Manifest.toml"])
        if !isempty(foreign)
            RunTests.copy_tree(pkg, headcopy, manifests)
            foreach(m -> rm(joinpath(basetree, m); force = true), ("Manifest.toml", "test/Manifest.toml"))
            head = headcopy
            println(
                "manifest: ",
                join(foreign, " and "),
                " is resolved by another Julia than $VERSION, ",
                "so neither side gets one, and the head runs from a copy without it",
            )
        elseif "Manifest.toml" in manifests
            lack = lacking(joinpath(pkg, "Manifest.toml"), joinpath(basetree, "Project.toml"))
            if isempty(lack)
                relocate_manifest(joinpath(pkg, "Manifest.toml"), joinpath(basetree, "Manifest.toml"), pkg)
                println("manifest: the head's Manifest.toml goes into the base tree")
            else
                println(
                    "manifest: the head's Manifest.toml lacks ",
                    join(lack, ", "),
                    " of the base's [deps], so the base resolves its own",
                )
            end
        else
            RunTests.copy_tree(pkg, headcopy)
            head = headcopy
            println("manifest: the head has no Manifest.toml, so each side resolves its own in a copy")
        end
        relocate_tree_paths(basetree, pkg)
        head == headcopy && relocate_tree_paths(headcopy, pkg)
        STOP_SIGNAL[] != 0 && return 128 + Int(STOP_SIGNAL[])
        ends = run_sides(rundir, Dict("base" => basetree, "head" => head), name, cases, timeout)
        STOP_SIGNAL[] != 0 && return 128 + Int(STOP_SIGNAL[])
        out, status, err_msg = analyse(rundir, ends; timeout)
        if err_msg !== nothing
            println(stderr, "hostile.jl: ", err_msg)
            return status
        end
        foreach(println, out)
        return status
    finally
        rm(basetree; recursive = true, force = true)
        rm(headcopy; recursive = true, force = true)
        filter!(d -> d != basetree && d != headcopy, CLEANUP_DIRS)
    end
end

if abspath(PROGRAM_FILE) == @__FILE__
    # An interrupt throws, so that the sides' process groups are killed on the way out;
    # SIGTERM enters `atexit` with code 128 (cleans up, flushes, and exits `128 + SIGTERM` via
    # `_exit`), and SIGHUP sets `STOP_SIGNAL` (returning `128 + SIGHUP`).
    Base.exit_on_sigint(false)
    atexit() do code
        cleanup_active!()
        flush(stdout)
        flush(stderr)
        if code == 128
            ccall(:_exit, Union{}, (Cint,), Cint(128 + Base.SIGTERM))
        end
    end
    h_sighup = start_sighup_handler()
    code = try
        main(ARGS)
    finally
        stop_sighup_handler(h_sighup)
    end
    exit(code)
end
