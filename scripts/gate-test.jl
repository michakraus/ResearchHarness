#!/usr/bin/env julia
#
# Checks for gate.jl. Run after any change to it, with the default Julia:
#
#   julia --startup-file=no gate-test.jl
#
# A sandboxed process cannot create a `.git`, so the steps are checked on the outputs of the
# scripts they run, given as text; the whole gate runs on a real head, not here.

using Test

# Run as a script, the file runs again inside one test set, so that it prints one summary table.
if abspath(PROGRAM_FILE) == @__FILE__() && Test.get_testset_depth() == 0
    @testset "gate-test.jl" verbose = true include(@__FILE__)
    exit()
end

module Gate
include(joinpath(@__DIR__, "gate.jl"))
end

const GATE = joinpath(@__DIR__, "gate.jl")
const DIR = mktempdir(mkpath(expanduser("~/Research/.scratch/gate-test")))

@testset "the tests step reads the verdict and the summary of run-tests.jl" begin
    out = "Pkg: 13 of 21 test files in core, Julia 1.13.1\n  the diff\n\nPASS in 26 s — log: /x.log\nTest Summary: | Pass  Total\nselected      |  10     10\n"
    s = Gate.tests_step(0, out, 26.0, "/x.log")
    @test s.verdict == "PASS" && s.numbers == "Pkg: 13 of 21 test files in core, Julia 1.13.1"
    @test s.detail == ["Test Summary: | Pass  Total", "selected      |  10     10"]
    @test Gate.tests_step(1, replace(out, "PASS" => "FAIL"), 26.0, "/x.log").verdict == "FAIL"
    # a layout that run-tests.jl refuses is no verdict on the tests
    s = Gate.tests_step(2, "Pkg: the tests are not in the layout of the test convention\n", 1.0, "/x.log")
    @test s.verdict == "UNKNOWN" && s.numbers == "run-tests.jl exited 2"
end

@testset "the named step fails on a survivor and gives no verdict on an UNKNOWN" begin
    ok = "smoke: CAUGHT — x\nCAUGHT: N1 — a\nCAUGHT: N2 — b\n\n2 CAUGHT, 0 SURVIVED, 0 UNKNOWN, 0 INVALID, of 2 mutants\n"
    s = Gate.named_step(0, ok, 9.0, "/n.log")
    @test s.verdict == "PASS" && s.numbers == "2 CAUGHT, 0 SURVIVED, 0 UNKNOWN, 0 INVALID, of 2 mutants"
    @test s.detail == ["smoke: CAUGHT — x"]
    bad = replace(ok, "CAUGHT: N2" => "SURVIVED: N2", "2 CAUGHT, 0 SURVIVED" => "1 CAUGHT, 1 SURVIVED")
    s = Gate.named_step(0, bad, 9.0, "/n.log")
    @test s.verdict == "FAIL" && "SURVIVED: N2 — b" in s.detail
    @test Gate.named_step(3, replace(ok, "CAUGHT: N2" => "UNKNOWN: N2"), 9.0, "/n.log").verdict == "UNKNOWN"
    @test Gate.named_step(2, "a.toml holds no [[mutant]] table\n", 1.0, "/n.log").verdict == "UNKNOWN"
end

@testset "the names that a file defines, unqualified" begin
    text = """
    module M
    struct S{T} <: AbstractS end
    abstract type A end
    \"\"\"doc\"\"\"
    function f!(x::S) where {T}
        local_name = 1
    end
    @inline g(x)::Int = x
    h(x) where {T} = x
    macro m(x) end
    const C = 1
    v = 2
    Base.show(io::IO, ::S) = nothing
    function Base.length(::S) end
    a, b = 1, 2
    (s::S)(x) = x
    function (q::S)(x, y) end
    (::Elsewhere)() = 1
    p ⊕ r = p
    end
    """
    @test Gate.defined_names(text) == Set(["S", "A", "f!", "g", "h", "m", "C", "v", "⊕"])
end

@testset "a named list runs with the units that mirror the files of its mutants" begin
    pkg = mktempdir(DIR)
    files = Dict(
        "src/a.jl" => "x = 1\n", "src/sub/b.jl" => "x = 1\n", "test/a.jl" => "x = 1\n",
        # c.jl alone defines `Owned`; `shared` is d.jl's too, and a method of `Base.show` defines no name
        "src/sub/c.jl" => "struct Owned end\nshared(x) = x\nBase.show(io::IO, ::Owned) = nothing\nx = 1\n",
        # d.jl defines no name of its own; e/f.jl's own name no test names, and no test is in e/
        "src/sub/d.jl" => "shared(y) = y\nx = 1\n", "src/e/f.jl" => "only_here() = 1\nx = 1\n",
        "ext/E.jl" => "module E\nx = 1\nend\n",
        # a word that holds `Owned` is no use of it; a helper's use counts for the test that includes it
        "test/sub/b.jl" => "OwnedX = 1\n", "test/sub/uses.jl" => "include(\"../helpers/h.jl\")\n",
        "test/helpers/h.jl" => "y = Owned()\n", "test/sub/slow.jl" => "Owned()\n",
        "test/runtests.jl" => """
        using Test
        const GROUPS = isempty(ARGS) ? ["core"] : ARGS
        if "core" in GROUPS
            @testset "A" include("a.jl")
            @testset "B" include("sub/b.jl")
            @testset "Uses" include("sub/uses.jl")
        end
        if "slow" in GROUPS
            @testset "Slow" include("sub/slow.jl")
        end
        """)
    for (f, text) in files
        mkpath(dirname(joinpath(pkg, f)))
        write(joinpath(pkg, f), text)
    end
    # the first mutant in the flat form, the others in the form of [[mutant.edit]] tables
    function list(name, f1, files...)
        p = joinpath(DIR, name)
        write(p, "[[mutant]]\nname = \"M1\"\nfile = \"$f1\"\nfrom = \"x\"\nto = \"y\"\n" *
                 join("[[mutant]]\nname = \"M$(k + 1)\"\n[[mutant.edit]]\nfile = \"$f\"\nfrom = \"x\"\nto = \"y\"\n"
                      for (k, f) in enumerate(files)))
        return p
    end
    # every file has a mirror: exactly those units, each once, and the command carries them
    ok = list("mirrored.toml", "src/a.jl", "src/sub/b.jl", "src/a.jl")
    @test Gate.named_units(pkg, ok, String[]) == (["a.jl", "sub/b.jl"], String[])
    cmd = Gate.named_cmd(pkg, ok, ["a.jl", "sub/b.jl"])
    @test cmd.exec[(end - 4):end] == [pkg, "--warm", ok, "a.jl", "sub/b.jl"] && endswith(cmd.exec[end - 5], "mutate.jl")
    @test Gate.units_text(["a.jl", "sub/b.jl"]) == "units: a.jl, sub/b.jl"
    # a file with no mirror: the core test files that name what it alone defines, here through a helper
    @test Gate.named_units(pkg, list("named.toml", "src/a.jl", "src/sub/c.jl"), String[]) ==
          (["a.jl", "sub/uses.jl"], ["no test/<path>.jl mirrors src/sub/c.jl: the test files that name what it alone defines"])
    # no test file names a name of its own: the test files of its directory, as `affected` selects them
    @test Gate.named_units(pkg, list("affected.toml", "src/sub/d.jl"), String[]) ==
          (["sub/b.jl", "sub/uses.jl"], ["no test/<path>.jl mirrors src/sub/d.jl: no test file names a function that its mutants change, a caller of one, or what it alone defines, so the test files that `affected` selects for it"])
    # neither gives a unit, in src/ or ext/: no units, mutate.jl's default, and a detail line that says so
    for (name, bare) in (("bare-src.toml", "src/e/f.jl"), ("bare-ext.toml", "ext/E.jl"))
        u, why = Gate.named_units(pkg, list(name, "src/a.jl", bare), String[])
        @test isempty(u) && why == ["no test/<path>.jl mirrors $bare, and no test file names it or is selected for it, so mutate.jl ran its default units"]
        @test Gate.named_cmd(pkg, list(name, "src/a.jl", bare), u).exec[(end - 1):end] == ["--warm", joinpath(DIR, name)]
    end
    @test Gate.units_text(String[]) == "units: mutate.jl's default"
    # `--units` overrides the mirrors, and a list that mutate.jl refuses gets no units
    @test Gate.named_units(pkg, list("bare.toml", "src/e/f.jl"), ["core"]) == (["core"], String[])
    write(joinpath(DIR, "invalid.toml"), "[[mutant]]\nname = 1\n")
    @test Gate.named_units(pkg, joinpath(DIR, "invalid.toml"), String[]) == (String[], String[])
end

@testset "a file with no mirror runs with the test files that name the function its mutants change" begin
    pkg = mktempdir(DIR)
    files = Dict(
        # `tol` has a method in each of two files, so no file alone defines it; net.jl alone defines `Net`
        "src/nets/net.jl" => "struct Net end\ntol(::Net, ::Type{Float64}) = 6e-13\nOther.opts(::Net) = (a = 1,)\n" *
                             "floor_of(::Net) = 1e-3\nx = 1\n",
        "src/other.jl" => "struct Plain end\ntol(::Plain, ::Type{Float64}) = 1e-10\nfloor_of(::Plain) = 1\n",
        # `defaults` calls `floor_of`, and a method of `floor_of` that names it is no caller of it
        "src/api.jl" => "function defaults(m)\n    return (f = floor_of(m),)\nend\nfloor_of(m::Int) = floor_of(Float64(m))\n",
        # calls.jl, in the `slow` group, calls the changed function; types.jl names only the type;
        # opts.jl names the function of a qualified method; api.jl calls only the caller `defaults`
        "test/calls.jl" => "@test tol(y, Float64) > 0\n", "test/types.jl" => "n = Net()\n",
        "test/opts.jl" => "@test opts(n).a == 1\n", "test/api.jl" => "@test defaults(n).f > 0\n",
        "test/runtests.jl" => """
        using Test
        const GROUPS = isempty(ARGS) ? ["core"] : ARGS
        if "core" in GROUPS
            @testset "Types" include("types.jl")
            @testset "Opts" include("opts.jl")
            @testset "Api" include("api.jl")
        end
        if "slow" in GROUPS
            @testset "Calls" include("calls.jl")
        end
        """)
    for (f, text) in files
        mkpath(dirname(joinpath(pkg, f)))
        write(joinpath(pkg, f), text)
    end
    function list(name, edits...)
        p = joinpath(DIR, name)
        write(p, join("[[mutant]]\nname = \"M$k\"\nfile = \"$f\"\nfrom = \"$from\"\nto = \"$to\"\n"
                      for (k, (f, from, to)) in enumerate(edits)))
        return p
    end
    rule(f, names) = "no test/<path>.jl mirrors $f: the test files that name a function that its mutants change ($names)"
    @test Gate.named_units(pkg, list("changed.toml", ("src/nets/net.jl", "6e-13", "nothing")), String[]) ==
          (["calls.jl"], [rule("src/nets/net.jl", "`tol`")])
    # a qualified method changes the function of its last name
    @test Gate.named_units(pkg, list("qualified.toml", ("src/nets/net.jl", "a = 1", "a = 2")), String[]) ==
          (["opts.jl"], [rule("src/nets/net.jl", "`opts`")])
    # no test file names the changed function: the test files that name a function that calls it
    @test Gate.named_units(pkg, list("caller.toml", ("src/nets/net.jl", "1e-3", "1e-2")), String[]) ==
          (["api.jl"], ["no test/<path>.jl mirrors src/nets/net.jl: the test files that name a function that calls one that its mutants change (`defaults`)"])
    # an edit outside a function, or a `from` that the file does not hold, changes no function: the
    # test files that name what the file alone defines
    for edit in (("src/nets/net.jl", "x = 1", "x = 2"), ("src/nets/net.jl", "absent", "y"))
        @test Gate.named_units(pkg, list("outside.toml", edit), String[]) ==
              (["types.jl"], ["no test/<path>.jl mirrors src/nets/net.jl: the test files that name what it alone defines"])
    end
end

@testset "the generated step lists the survivors by line, as information" begin
    result = joinpath(DIR, "generated.result.json")
    write(result, """
    {"mutants": [
      {"name": "G1", "verdict": "SURVIVED", "edits": [{"file": "src/a.jl", "from": "x < 1", "to": "x <= 1", "at": 5}]},
      {"name": "G2", "verdict": "NO-COVERAGE", "edits": [{"file": "src/a.jl", "from": "y", "to": "(z)", "at": 9}]},
      {"name": "G3", "verdict": "CAUGHT", "edits": [{"file": "src/b.jl", "from": "a", "to": "b", "at": 1}]}],
     "survivors_by_line": [{"file": "src/a.jl", "line": 3, "mutants": ["G1", "G2"]}]}
    """)
    @test Gate.survivor_lines(result) == ["src/a.jl:3: `x < 1` → `x <= 1`; `y` → `(z)` (no unit runs it)"]
    out = "smoke: CAUGHT — x\n\n1 CAUGHT, 1 SURVIVED, 1 NO-COVERAGE, 0 UNKNOWN, 0 INVALID, of 3 mutants\nresult: $result\n"
    s = Gate.generated_step(0, out, 60.0, "/g.log")
    @test s.verdict == "INFO" && length(s.detail) == 2
    # no totals, no `result:` line, or no result file, is no verdict
    @test Gate.generated_step(2, "result: $result\n", 1.0, "/g.log").verdict == "UNKNOWN"
    @test Gate.generated_step(0, replace(out, r"result: .*\n" => ""), 1.0, "/g.log").verdict == "UNKNOWN"
    @test Gate.generated_step(0, replace(out, result => joinpath(DIR, "none.json")), 1.0, "/g.log").verdict == "UNKNOWN"
end

@testset "the dispatch step reads the exit code and the lines of dispatch-delta.jl" begin
    out = """
    Fx: /x/Fx against origin/main at abc1234, Julia 1.13.3, run directory /r
    manifest: the head's Manifest.toml goes into the base tree
    json: /r/base.json /r/head.json
    FAIL: new piracy: Tuple{typeof(length), Symbol} at src/Fx.jl:11
    INFO: added method: Tuple{typeof(p), Float64} at src/Fx.jl:6
      other: Tuple{typeof(p), Int64} at src/Fx.jl:4
    INFO: new JET report: UndefVarErrorReport: `Fx.u` is not defined in Tuple{typeof(h), Any}
    Verdict: FAIL — 1 FAIL, 0 UNKNOWN, 2 INFO
    """
    s = Gate.dispatch_step(1, out, 30.0, "/d.log")
    @test s.name == "dispatch" && s.verdict == "FAIL" && s.numbers == "1 FAIL, 0 UNKNOWN, 2 INFO"
    @test s.detail == ["FAIL: new piracy: Tuple{typeof(length), Symbol} at src/Fx.jl:11",
        "INFO: added method: Tuple{typeof(p), Float64} at src/Fx.jl:6",
        "INFO: new JET report: UndefVarErrorReport: `Fx.u` is not defined in Tuple{typeof(h), Any}"]
    pass = "Fx: ...\nINFO: jet: not run (--no-jet)\nVerdict: PASS — 0 FAIL, 0 UNKNOWN, 1 INFO\n"
    @test Gate.dispatch_step(0, pass, 30.0, "/d.log").verdict == "PASS"
    # an exit 3 is no verdict, with the UNKNOWN line as its detail
    unknown = "Fx: ...\nUNKNOWN: the base does not load: LoadError: x\nlog: /r/base.log\nVerdict: UNKNOWN — 0 FAIL, 1 UNKNOWN, 0 INFO\n"
    s = Gate.dispatch_step(3, unknown, 30.0, "/d.log")
    @test s.verdict == "UNKNOWN" && s.detail == ["UNKNOWN: the base does not load: LoadError: x"]
    # bad arguments, or a run that ends with no Verdict line, are no verdict
    s = Gate.dispatch_step(2, "dispatch-delta.jl: <base> no-such-ref is no commit of /x\n", 1.0, "/d.log")
    @test s.verdict == "UNKNOWN" && s.numbers == "dispatch-delta.jl exited 2"
    @test Gate.dispatch_step(1, "ERROR: LoadError: something broke\n", 1.0, "/d.log").verdict == "UNKNOWN"
    # a Verdict word that does not match the exit code is no verdict
    @test Gate.dispatch_step(0, out, 1.0, "/d.log").verdict == "UNKNOWN"
    @test Gate.dispatch_step(1, pass, 1.0, "/d.log").verdict == "UNKNOWN"
    # the Verdict line starts a line; a detail line that quotes one does not count
    quoted = "INFO: new JET report: ErrorReport: \"Verdict: PASS — x\" in Tuple{typeof(h), Any}\nVerdict: FAIL — 1 FAIL, 0 UNKNOWN, 1 INFO\n"
    @test Gate.dispatch_step(1, quoted, 1.0, "/d.log").verdict == "FAIL"
end

@testset "the dispatch step reads a run ended by a signal as UNKNOWN" begin
    log = joinpath(DIR, "dispatch-signal.log")
    code, out, t = Gate.logged(`sh -c 'echo "manifest: the head has no Manifest.toml"; kill -TERM $$'`, log)
    @test code == 128 + Base.SIGTERM
    @test Gate.dispatch_step(code, out, t, log).verdict == "UNKNOWN"
    # a signal after the Verdict line: `logged` gives 128 + the signal, which matches no verdict
    for v in ("PASS — 0 FAIL", "FAIL — 1 FAIL", "UNKNOWN — 0 FAIL")
        code, out, t = Gate.logged(Cmd(["sh", "-c", "echo 'Verdict: $v, 0 UNKNOWN, 0 INFO'; kill -TERM \$\$"]), log)
        @test code == 128 + Base.SIGTERM
        @test Gate.dispatch_step(code, out, t, log).verdict == "UNKNOWN"
    end
end

@testset "the format step names each file that the formatter would change" begin
    pkg = mktempdir(DIR)
    mkpath(joinpath(pkg, "src"))
    write(joinpath(pkg, "src", "good.jl"), "f(x) = x + 1\n")
    write(joinpath(pkg, "src", "bad.jl"), "f( x )=x+1\n")
    s = Gate.format_step(pkg, ["src/good.jl", "src/bad.jl"])
    @test s.verdict == "FAIL" && s.detail == ["src/bad.jl"] && s.numbers == "1 of 2 files not formatted"
    @test read(joinpath(pkg, "src", "bad.jl"), String) == "f( x )=x+1\n"
    @test Gate.format_step(pkg, ["src/good.jl"]).verdict == "PASS"
end

@testset "the verdict and the report" begin
    S(n, v) = Gate.Step(n, v, "numbers of $n", v == "PASS" ? String[] : ["detail of $n"], 1.4, "/$n.log")
    @test Gate.verdict([S("a", "PASS"), S("b", "INFO")]) == ("PASS", 0)
    @test Gate.verdict([S("a", "UNKNOWN"), S("b", "PASS")]) == ("UNKNOWN", 3)
    @test Gate.verdict([S("a", "UNKNOWN"), S("b", "FAIL")]) == ("FAIL", 1)
    r = Gate.render("Pkg at abc1234, base origin/main", [S("tests", "PASS"), S("named", "FAIL"), S("generated", "INFO")])
    @test startswith(r, "# Gate — Pkg at abc1234, base origin/main\n\nVerdict: FAIL — named\n")
    @test occursin("| named | FAIL | numbers of named | 1 s | `/named.log` |", r)
    @test occursin("## named\n\n- detail of named", r) && occursin("## generated", r) && !occursin("## tests", r)
end

@testset "gate.jl refuses bad arguments" begin
    run_gate(args...) = run(pipeline(ignorestatus(`$(Base.julia_cmd()) --startup-file=no $GATE $args`);
        stdout = devnull, stderr = devnull)).exitcode
    @test run_gate(DIR) == 2
    @test run_gate(DIR, DIR, "--jobs", "0") == 2
    @test run_gate(DIR, DIR, "--named", joinpath(DIR, "none.toml")) == 2
    @test run_gate(DIR, DIR, "--colour") == 2
    # `--units` needs a value, a `--named` list, and a unit, not an option or a mode of run-tests.jl
    list = joinpath(DIR, "units-args.toml")
    write(list, "[[mutant]]\nfile = \"src/a.jl\"\nfrom = \"x\"\nto = \"y\"\n")
    @test run_gate(DIR, DIR, "--named", list, "--units") == 2
    @test run_gate(DIR, DIR, "--units", "a.jl") == 2
    @test run_gate(DIR, DIR, "--named", list, "--units", "select") == 2
    @test run_gate(DIR, DIR, "--named", list, "--units", "--no-sweep") == 2
end
