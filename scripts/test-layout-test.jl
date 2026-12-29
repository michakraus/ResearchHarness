#!/usr/bin/env julia
#
# Checks for test-layout.jl. Companion to it; run after any change to it.
#
#   julia --startup-file=no test-layout-test.jl
#
# A fixture repository in the form of the convention must pass with exit 0 and no output. Each
# mutation of it breaks one rule and must exit 1 with a line that names exactly that rule. The
# end-to-end test of the parallel template loads ParallelTestRunner from the harness's Julia
# environment, $RESEARCH_HARNESS_JULIA or ~/.local/share/research-harness/julia/.

using Test

# Run as a script, the file runs again inside one test set, so that it prints one summary table.
if abspath(PROGRAM_FILE) == @__FILE__() && Test.get_testset_depth() == 0
    @testset "test-layout-test.jl" verbose = true include(@__FILE__)
    exit()
end

const SCRIPT = joinpath(@__DIR__, "test-layout.jl")

module L
include(joinpath(@__DIR__, "test-layout.jl"))
end

const RUNTESTS = """
using SafeTestsets

const GROUPS = isempty(ARGS) ? ["core", "slow"] : ARGS

if "core" in GROUPS
    @safetestset "Aqua" include("quality/aqua.jl")
    @safetestset "ExplicitImports" include("quality/explicit_imports.jl")
    @safetestset "Options" include("base/options.jl")
    @safetestset "Whole package" include("integration/solve.jl")
end
if "doctests" in GROUPS
    @safetestset "Doctests" include("quality/doctests.jl")
end
if "broken" in GROUPS
    @safetestset "Old API" include("base/old_api.jl")   # issue #12
end
"""

const ROOT_PROJECT = """
name = "Fixture"
uuid = "01234567-89ab-cdef-0123-456789abcdef"

[deps]
Shared = "11111111-1111-1111-1111-111111111111"

[weakdeps]
Weak = "22222222-2222-2222-2222-222222222222"

[compat]
Shared = "1.2"
Weak = "0.3"
"""

const TEST_PROJECT = """
[deps]
ExplicitImports = "7d51a73a-1435-4ff3-83d9-f097790105c7"
SafeTestsets = "1bc83da4-3b8d-516f-aca4-4fe02f6d838f"
Shared = "11111111-1111-1111-1111-111111111111"
TestOnly = "33333333-3333-3333-3333-333333333333"
Weak = "22222222-2222-2222-2222-222222222222"

[compat]
ExplicitImports = "1.15"
"""

const DOCS_PROJECT = """
[deps]
Documenter = "e30172f5-a6a5-5a46-863b-614d45cd2de4"
Fixture = "01234567-89ab-cdef-0123-456789abcdef"

[compat]
Documenter = "1"
"""

const FILES = Dict(
    "Project.toml" => ROOT_PROJECT,
    "src/Fixture.jl" => "module Fixture\n\"\"\"\n```jldoctest\njulia> 1\n1\n```\n\"\"\"\nf() = 1\nend\n",
    "src/base/options.jl" => "g() = 2\n",
    "test/Project.toml" => TEST_PROJECT,
    "test/runtests.jl" => RUNTESTS,
    "test/quality/aqua.jl" => "using Aqua, Fixture\nAqua.test_all(Fixture)\n",
    "test/quality/explicit_imports.jl" => "using ExplicitImports, Fixture, Test\ntest_explicit_imports(Fixture)\n",
    "test/quality/doctests.jl" => "using Documenter, Fixture\ndoctest(Fixture; manual = false)\n",
    "test/base/options.jl" => "using Test, Random, Fixture\nRandom.seed!(1)\ninclude(\"../helpers/data.jl\")\n@test rand() < 2\n",
    "test/base/old_api.jl" => "using Test, Fixture\n@test_broken Fixture.h() == 1   # issue #12\n",
    "test/integration/solve.jl" => "using Test, Fixture\n@test Fixture.f() == 1\n",
    "test/helpers/data.jl" => "data() = 1\n"
)

const Changes = Dict{String, Union{String, Nothing}}

"Write the fixture with `changes` applied (`nothing` deletes a file) and return its directory."
function fixture(changes = Changes())
    dir = mktempdir()
    for (path, text) in merge(Changes(FILES), changes)
        text === nothing && continue
        mkpath(dirname(joinpath(dir, path)))
        write(joinpath(dir, path), text)
    end
    return dir
end

"Run `test-layout.jl --check` on a directory; return (exit code, stdout lines)."
function check(dir)
    out = IOBuffer()
    code = run(pipeline(
        ignorestatus(`$(Base.julia_cmd()) --startup-file=no $SCRIPT --check $dir`);
        stdout = out, stderr = devnull)).exitcode
    return code, filter(!isempty, split(String(take!(out)), '\n'))
end

"The runtests.jl of the fixture with each `from => to` applied; each `from` must occur in it."
function rt(pairs...)
    for p in pairs
        occursin(first(p), RUNTESTS) || error("not in RUNTESTS: $(repr(first(p)))")
    end
    Changes("test/runtests.jl" => replace(RUNTESTS, pairs...))
end

const DOCTESTS_SLOW = "if \"slow\" in GROUPS\n    @safetestset \"Doctests\" include(\"quality/doctests.jl\")\nend\n"
const AQUA_LINE = "    @safetestset \"Aqua\" include(\"quality/aqua.jl\")\n"
const EI_LINE = "    @safetestset \"ExplicitImports\" include(\"quality/explicit_imports.jl\")\n"
const DOCTESTS_GROUP = "if \"doctests\" in GROUPS\n    @safetestset \"Doctests\" include(\"quality/doctests.jl\")\nend\n"
const OTHER_IN_DOCTESTS = "if \"doctests\" in GROUPS\n    @safetestset \"Other\" include(\"base/other.jl\")\nend\n"
# test/quality/doctests.jl in the group `core`
const DOCTESTS_IN_CORE = rt(DOCTESTS_GROUP => "",
    AQUA_LINE =>
        AQUA_LINE * "    @safetestset \"Doctests\" include(\"quality/doctests.jl\")\n")
# test/top.jl, listed in `core`
const TOP_LISTED = merge(
    rt(AQUA_LINE => AQUA_LINE * "    @safetestset \"Top\" include(\"top.jl\")\n"),
    Changes("test/top.jl" => "using Test, Fixture\n@test Fixture.f() == 1\n"))

# The fixture's runtests.jl in the parallel form: the template of the convention, verbatim, with
# the fixture's table. The test sets compare it with the template that test-layout.jl holds.
const PARALLEL = """
using ParallelTestRunner
using Fixture

const TESTS = [
    "core" => [
        "Aqua" => "quality/aqua.jl",
        "ExplicitImports" => "quality/explicit_imports.jl",
        "Options" => "base/options.jl",
        "Whole package" => "integration/solve.jl",
    ],
    "doctests" => [
        "Doctests" => "quality/doctests.jl",
    ],
    "broken" => [
        "Old API" => "base/old_api.jl",   # issue #12
    ],
]

const SELECTED = filter(!startswith("--"), ARGS)
const GROUPS = isempty(SELECTED) ? ["core", "slow"] : SELECTED
const UNKNOWN = setdiff(SELECTED, first.(TESTS))
isempty(UNKNOWN) ||
    error("no test group ", join(UNKNOWN, ", "), " in runtests.jl; its groups are ", join(first.(TESTS), ", "))

runtests(Fixture, filter(startswith("--"), ARGS);
    testsuite = Dict(label => :(include(\$(joinpath(@__DIR__, path))))
                     for (group, files) in TESTS if group in GROUPS for (label, path) in files),
    serial = [label for (group, files) in TESTS if group in ("metal", "cuda") for (label, _) in files],
    serial_position = :after,
    retries = 0,
    exeflags = ["--threads=\$(Threads.nthreads())"],
    max_default_jobs = max(1, Sys.CPU_THREADS ÷ Threads.nthreads()))
"""

"The parallel runtests.jl of the fixture with each `from => to` applied; each `from` must occur in it."
function prt(pairs...)
    for p in pairs
        occursin(first(p), PARALLEL) || error("not in PARALLEL: $(repr(first(p)))")
    end
    Changes("test/runtests.jl" => replace(PARALLEL, pairs...))
end

const PPLAIN = "const GROUPS = isempty(SELECTED) ? [\"core\", \"slow\"] : SELECTED\n"
const PPLATFORM = "const GROUPS = isempty(SELECTED) ? (Sys.isapple() && Sys.ARCH === :aarch64 ? [\"core\", \"slow\", \"metal\"] : [\"core\", \"slow\"]) : SELECTED\n"
const PBROKEN = "    \"broken\" => [\n"
const PRUNTESTS = "runtests(Fixture, filter(startswith(\"--\"), ARGS);\n"

@testset "a repository in form passes" begin
    code, lines = check(fixture())
    @test code == 0
    @test isempty(lines)
end

@testset "a repository in the parallel form passes" begin
    code, lines = check(fixture(prt()))
    @test code == 0
    @test isempty(lines)
    # the form is `using ParallelTestRunner`; a file without it is in the serial form, or in none
    @test L.layout(fixture(prt())).form === :parallel
    @test L.layout(fixture()).form === :serial
    @test L.layout(fixture(rt("using SafeTestsets\n" => ""))).form === :serial
    # each pair of TESTS is one entry, with its group, label and line
    es = L.layout(fixture(prt())).entries
    @test [(e.group, e.label, relpath(e.path, dirname(e.file)), e.line) for e in es] == [
        ("core", "Aqua", "quality/aqua.jl", 6),
        ("core", "ExplicitImports", "quality/explicit_imports.jl", 7),
        ("core", "Options", "base/options.jl", 8),
        ("core", "Whole package", "integration/solve.jl", 9),
        ("doctests", "Doctests", "quality/doctests.jl", 12),
        ("broken", "Old API", "base/old_api.jl", 15)]
    @test all(e -> e.kind === :parallel && basename(e.file) == "runtests.jl", es)
end

@testset "the parallel form of the fixture is the template that test-layout.jl holds" begin
    table = match(r"const TESTS = (\[.*?\n\])\n"s, PARALLEL).captures[1]
    statements(text) = L.without_lines(Meta.parseall(text)).args
    @test statements(L.parallel_runtests("Fixture", table, "[\"core\", \"slow\"]")) ==
          statements(PARALLEL)
    # no retry hides a failure
    @test occursin("retries = 0,", L.PARALLEL_RUNTESTS)
end

"test/base/options.jl of the fixture, drawing with `draw` and no seed."
function unseeded(draw)
    Changes("test/base/options.jl" => "using Test, Random, Fixture\ninclude(\"../helpers/data.jl\")\n@test length($draw) > 0\n")
end

"test/quality/aqua.jl of the fixture, with `body` as the keywords of `Aqua.test_all`."
function aqua(body)
    Changes("test/quality/aqua.jl" => "using Aqua, Fixture\nAqua.test_all(Fixture; $body)\n")
end

"The test/Project.toml of the fixture with each `from => to` applied."
tp(pairs...) = Changes("test/Project.toml" => replace(TEST_PROJECT, pairs...))

# rule tag => the mutation that breaks that rule alone, sorted by rule tag
const MUTATIONS = [
    "D1" => Changes("test/Project.toml" => nothing),
    "D1" => Changes("Project.toml" =>
        FILES["Project.toml"] * "\n[targets]\ntest = [\"Test\"]\n"),
    "D1" => Changes("Project.toml" =>
        FILES["Project.toml"] * "\n  [targets]\n  test = [\"Test\"]\n"),
    "D1" => Changes("Project.toml" =>
        FILES["Project.toml"] *
        "\n[extras]\nTest = \"8dfed614-e22c-5e08-85e1-65c5234f0b40\"\n"),
    "D1" => Changes("Project.toml" => nothing),
    "D2" => rt("using SafeTestsets\n" => "using SafeTestsets, Test\n@test 1 == 1\n"),
    "D2" =>
        rt("    @safetestset \"Options\" include(\"base/options.jl\")" => "    @testset \"Options\" begin include(\"base/options.jl\") end"),
    "D2" => rt("using SafeTestsets\n" => ""),
    "D2" =>
        rt("    @safetestset \"Whole package\" include(\"integration/solve.jl\")" => "    include(\"integration/solve.jl\")"),
    "D2" => merge(
        rt("    @safetestset \"Whole package\" include(\"integration/solve.jl\")" => "    @safetestset \"Whole package\" include(\"integration/runtests.jl\")"),
        Changes("test/integration/solve.jl" => nothing,
            "test/integration/runtests.jl" => "using Test, Fixture\n@test Fixture.f() == 1\n")),
    "D2" => rt("end\nif \"doctests\" in GROUPS" => "else\nend\nif \"doctests\" in GROUPS"),
    "D2" =>
        rt("if \"broken\" in GROUPS" => "if \"core\" in GROUPS\nend\nif \"broken\" in GROUPS"),
    "D2" => rt("using SafeTestsets\n" => "using SafeTestsets\nusing SafeTestsets\n"),
    # the parallel form: TESTS is not a literal (a chained assignment, a name, a comprehension)
    "D2" => prt("const TESTS = [" => "const TESTS = TABLE = ["),
    "D2" => prt("const TESTS = [" => "const TESTS = TABLE\nconst TABLE = ["),
    "D2" => prt("const TESTS = [" => "const TESTS = [g => [] for g in (\"core\",)]\nconst TABLE = ["),
    # a group that is no string, files that are no vector, a path that is no string
    "D2" => prt("\"core\" => [" => "CORE => ["),
    "D2" => prt("\"doctests\" => [\n        \"Doctests\" => \"quality/doctests.jl\",\n    ]," =>
        "\"doctests\" => DOCTESTS,"),
    "D2" => prt("\"Aqua\" => \"quality/aqua.jl\"" => "\"Aqua\" => joinpath(\"quality\", \"aqua.jl\")"),
    # no TESTS
    "D2" => prt("const TESTS = [" => "const TABLE = ["),
    # a group with no file, a group twice (`no group core` also triggers D4 and is in PARALLEL_CASES)
    "D2" => prt(PBROKEN => "    \"slow\" => [],\n" * PBROKEN),
    "D2" => prt("        \"Whole package\"" => "    ],\n    \"core\" => [\n        \"Whole package\""),
    # a statement of the template changed: retries, SELECTED from ARGS, another package
    "D2" => prt("retries = 0," => "retries = 2,"),
    "D2" => prt("const SELECTED = filter(!startswith(\"--\"), ARGS)" => "const SELECTED = ARGS"),
    "D2" => prt("using Fixture\n" => "using Other\n"),
    "D2" => prt(PRUNTESTS => replace(PRUNTESTS, "Fixture" => "Other")),
    "D2" => prt("isempty(UNKNOWN) ||" => "isempty(UNKNOWN) &&"),
    # a statement outside the template, a statement out of its order, a statement twice
    "D2" => prt("using Fixture\n" => "using Fixture\nusing Test\n"),
    "D2" => prt("using ParallelTestRunner\nusing Fixture\n" => "using Fixture\nusing ParallelTestRunner\n"),
    "D2" => prt("using Fixture\n" => "using Fixture\nusing Fixture\n"),
    # both forms in one file
    "D2" => prt("using ParallelTestRunner\n" => "using ParallelTestRunner\nusing SafeTestsets\n"),
    "D2" => prt(PRUNTESTS => "if \"core\" in GROUPS\nend\n" * PRUNTESTS),
    # a nested runtests.jl in TESTS
    "D2" => merge(prt("integration/solve.jl" => "integration/runtests.jl"),
        Changes("test/integration/solve.jl" => nothing,
            "test/integration/runtests.jl" => "using Test, Fixture\n@test Fixture.f() == 1\n")),
    "D3" => merge(
        Changes("test/base/options.jl" => nothing,
            "test/solvers/options.jl" => FILES["test/base/options.jl"]),
        rt("base/options.jl" => "solvers/options.jl")),
    # a listed file at the top level of test/ with no src/<name>.jl
    "D3" => TOP_LISTED,
    "D4" => merge(Changes("test/quality/aqua.jl" => nothing), rt(AQUA_LINE => "")),
    "D4" => merge(Changes("test/quality/explicit_imports.jl" => nothing), rt(EI_LINE => "")),
    "D5" => rt("\"core\", \"slow\"]" => "\"core\"]"),
    "D5" => rt("if \"broken\" in GROUPS" => "if \"extra\" in GROUPS"),
    "D5" =>
        Changes("test/integration/solve.jl" => "using Test, Fixture\nif haskey(ENV, \"CI\")\n    @test Fixture.f() == 1\nend\n"),
    "D5" => rt("const GROUPS = isempty(ARGS) ? [\"core\", \"slow\"] : ARGS\n" => ""),
    "D5" =>
        rt("const GROUPS = isempty(ARGS) ? [\"core\", \"slow\"] : ARGS\n" => "const GROUPS = isempty(ARGS) ? [\"core\", \"slow\"] : ARGS\nconst GROUPS = isempty(ARGS) ? [\"core\", \"slow\"] : ARGS\n"),
    "D5" =>
        Changes("test/integration/solve.jl" => "using Test, Fixture\nfor g in ARGS\n    @test Fixture.f() == 1\nend\n"),
    "D5" =>
        Changes("test/integration/solve.jl" => "using Test, Fixture\n@test Fixture.f() == 1 skip = haskey(ENV, \"CI\")   # issue #3\n"),
    # the parallel form: GROUPS from ARGS, GROUPS twice, no GROUPS, a group outside the names
    "D5" => prt(PPLAIN => "const GROUPS = isempty(ARGS) ? [\"core\", \"slow\"] : ARGS\n"),
    "D5" => prt(PPLAIN => PPLAIN * PPLAIN),
    "D5" => prt(PPLAIN => ""),
    "D5" => prt(PBROKEN => "    \"extra\" => [\n"),
    "D7" =>
        Changes("test/base/old_api.jl" => "using Test, Fixture\n@test_broken Fixture.h() == 1\n"),
    "D7" =>
        Changes("test/base/old_api.jl" => "using Test, Fixture\nTest.@test_broken Fixture.h() == 1\n"),
    "D7" =>
        Changes("test/base/old_api.jl" => "using Test, Fixture\n@test Fixture.h() == 1 broken = true\n"),
    "D7" =>
        Changes("test/base/old_api.jl" => "using Test, Fixture\n@test Fixture.h() == 1 skip = true\n"),
    "D7" =>
        Changes("test/base/old_api.jl" => "using Test, Fixture\n@test_skip Fixture.h() == 1\n"),
    "D7" => aqua("deps_compat = (; broken = true)"),
    "D7" => aqua("piracies = (broken = true,)"),
    "D7" =>
        aqua("\n    ambiguities = false,   # issue #3\n    piracies = (; broken = true)"),
    "D8" => Changes("test/base/unlisted.jl" => "using Test\n@test true\n"),
    "D8" =>
        rt("    @safetestset \"Whole package\"" => "    @safetestset \"Again\" include(\"base/options.jl\")\n    @safetestset \"Whole package\""),
    "D8" =>
        rt("    @safetestset \"Whole package\"" => "    @safetestset \"Missing\" include(\"base/missing.jl\")\n    @safetestset \"Whole package\""),
    "D8" =>
        rt("    @safetestset \"Whole package\"" => "    @safetestset \"Helper\" include(\"helpers/data.jl\")\n    @safetestset \"Whole package\""),
    "D8" => Changes("test/base/runtests.jl" => "using Test\n@test true\n"),
    # the parallel form: an unlisted file, a path twice in one group and in two, a missing file
    "D8" => merge(prt(), Changes("test/base/unlisted.jl" => "using Test\n@test true\n")),
    "D8" => prt("        \"Whole package\"" => "        \"Again\" => \"base/options.jl\",\n        \"Whole package\""),
    "D8" => prt(PBROKEN => "    \"slow\" => [\n        \"Again\" => \"base/options.jl\",\n    ],\n" * PBROKEN),
    "D8" => prt("        \"Whole package\"" => "        \"Missing\" => \"base/missing.jl\",\n        \"Whole package\""),
    "D9" => merge(Changes("test/quality/doctests.jl" => nothing), rt(DOCTESTS_GROUP => "")),
    "D9" => DOCTESTS_IN_CORE,
    # test/quality/doctests.jl in the group `slow`
    "D9" => rt(DOCTESTS_GROUP => DOCTESTS_SLOW),
    "D9" => merge(
        Changes("test/quality/doctests.jl" => nothing,
            "src/Fixture.jl" => "module Fixture\nf() = 1\nend\n",
            "docs/src/index.md" => "```jldoctest\njulia> 1\n1\n```\n"),
        rt(DOCTESTS_GROUP => "")),
    # the group `doctests` holds test/quality/doctests.jl and no other file
    "D9" => merge(rt(DOCTESTS_GROUP => DOCTESTS_SLOW * OTHER_IN_DOCTESTS),
        Changes("test/base/other.jl" => "using Test, Fixture\n@test Fixture.f() == 1\n")),
    "D9" => merge(
        rt(DOCTESTS_GROUP => replace(DOCTESTS_GROUP,
            "end\n" => "    @safetestset \"Other\" include(\"base/other.jl\")\nend\n")),
        Changes("test/base/other.jl" => "using Test, Fixture\n@test Fixture.f() == 1\n")),
    # the parallel form: test/quality/doctests.jl in `core`, another file in `doctests`
    "D9" => prt("    \"doctests\" => [\n        \"Doctests\" => \"quality/doctests.jl\",\n    ],\n" => "",
        "        \"Whole package\"" => "        \"Doctests\" => \"quality/doctests.jl\",\n        \"Whole package\""),
    "D9" => merge(
        prt("\"Doctests\" => \"quality/doctests.jl\",\n" => "\"Doctests\" => \"quality/doctests.jl\",\n        \"Other\" => \"base/other.jl\",\n"),
        Changes("test/base/other.jl" => "using Test, Fixture\n@test Fixture.f() == 1\n")),
    "D10" => rt("   # issue #12" => ""),
    # the parallel form: no issue on the pair's line, and the issue on the line of its group
    "D10" => prt("   # issue #12" => ""),
    "D10" => prt("   # issue #12" => "", PBROKEN => "    \"broken\" => [   # issue #12\n"),
    "compat" => tp("[compat]\n" => "[compat]\nShared = \"1.2\"\n"),
    "compat" => tp("[compat]\n" => "[compat]\nShared = \"1.3\"\n"),
    "compat" => tp("[compat]\n" => "[compat]\nWeak = \"0.3\"\n"),
    "compat" => tp("Shared = \"11111111-1111-1111-1111-111111111111\"\n" => "",
        "[compat]\n" => "[compat]\nShared = \"1.2\"\n"),
    "compat" => Changes("docs/Project.toml" =>
        replace(DOCS_PROJECT, "[compat]\n" => "[compat]\nShared = \"1.2\"\n")),
    "label" => rt("\"Whole package\"" => "\"Options\""),
    "label" => rt("\"Whole package\"" => "\"Whole \$(1) package\""),
    # the parallel form: a label twice, an interpolated label, a label that is no string
    "label" => prt("\"Whole package\"" => "\"Options\""),
    "label" => prt("\"Whole package\"" => "\"Whole \$(1) package\""),
    "label" => prt("\"Whole package\"" => "WHOLE"),
    "seed" =>
        Changes("test/base/options.jl" => "using Test, Fixture\ninclude(\"../helpers/data.jl\")\n@test rand() < 2\n"),
    "seed" =>
        Changes("test/base/options.jl" => "using Test, Random, Fixture\ninclude(\"../helpers/data.jl\")\n@test Random.rand() < 2\n"),
    "seed" =>
        Changes("test/base/options.jl" => "using Test, Random, Fixture\n# Random.seed!(1) is not called\ninclude(\"../helpers/data.jl\")\n@test rand() < 2\n"),
    "seed" => unseeded("rand.(1:3)"),
    "seed" => unseeded("Random.rand.(1:3)"),
    "seed" => unseeded("bitrand(3)"),
    "seed" => unseeded("sprand(3, 3, 0.5)"),
    "seed" => unseeded("randstring(3)"),
    "using" => Changes("test/integration/solve.jl" => "@test 1 == 1\n")
]

"The rule tags in their order: D1 to D10 by number, then the named rules by name."
tagkey(t) = startswith(t, "D") ? (0, parse(Int, t[2:end]), "") : (1, 0, t)

@testset "MUTATIONS is sorted by rule tag" begin
    @test issorted(first.(MUTATIONS); by = tagkey)
end

@testset "what is no violation" for change in (
# a test-only dependency with no bound, and one with a bound (M5/M1 keep those)
    tp("[compat]\n" => "[compat]\nTestOnly = \"2\"\n"),
# a docs-only dependency with a bound
    Changes("docs/Project.toml" => DOCS_PROJECT),
# a shared dependency that test/Project.toml does not list
    tp("Weak = \"22222222-2222-2222-2222-222222222222\"\n" => ""),
# a listed file at the top level of test/ that mirrors src/<name>.jl (D3)
    merge(TOP_LISTED, Changes("src/top.jl" => "t() = 1\n")),
# a listed file at the top level of test/ in a repository with no src/ (D3)
    merge(TOP_LISTED,
    Changes("src/Fixture.jl" => nothing, "src/base/options.jl" => nothing)),
# a `broken` mark with its issue on its line
    Changes("test/base/old_api.jl" => "using Test, Fixture\n@test Fixture.h() == 1 broken = true   # issue #12\n@test_skip Fixture.h() == 1   # issue #12\n"),
    aqua("\n    piracies = (; broken = true),   # issue #3\n    ambiguities = false"),
    aqua("piracies = (; broken = false)"),
# `broken = false` beside a marked line
    aqua("\n    piracies = (; broken = true),   # issue #3\n    ambiguities = (; broken = false)"),
# a seeded draw by broadcast
    Changes("test/base/options.jl" => "using Test, Random, Fixture\nRandom.seed!(1)\ninclude(\"../helpers/data.jl\")\n@test length(rand.(1:3)) == 3\n"),
# a separate suite: an environment below its top directory, and a runner that reads ARGS, that
# mirrors no source directory, that no runtests.jl lists, and that has no issue on a `@test_skip`
    Changes("test/gpu/metal/Project.toml" => "[deps]\n",
        "test/gpu/runtests.jl" => "using Test\nfor b in ARGS\n    @test_skip b == \"metal\"\nend\n"),
# an environment for a workflow, with no test file (`test/symbolic/`)
    Changes("test/symbolic/Project.toml" => "[deps]\n"))
    code, lines = check(fixture(change))
    @test code == 0
    @test isempty(lines)
end

@testset "a directory is a separate suite only with an environment and no listed file" begin
    runner = "using Test\nfor b in ARGS\n    @test b == \"metal\"\nend\n"
    # without its environment, the device runner is a file of the suite, and breaks three rules
    code, lines = check(fixture(Changes("test/gpu/runtests.jl" => runner)))
    @test code == 1
    @test sort([match(r"\[(\w+)\]", l).captures[1] for l in lines]) == ["D3", "D5", "D8"]
    # a listed file keeps its directory under every rule, whatever environment it holds
    dir = fixture(merge(
        rt(AQUA_LINE => AQUA_LINE * "    @safetestset \"Symbolic\" include(\"symbolic/x.jl\")\n"),
        Changes("test/symbolic/Project.toml" => "[deps]\n",
            "test/symbolic/x.jl" => "using Test, Fixture\nif haskey(ENV, \"CI\")\n    @test Fixture.f() == 1\nend\n")))
    code, lines = check(dir)
    @test code == 1
    @test any(l -> occursin("[D5] symbolic/x.jl", l), lines)
    @test any(l -> occursin("[D3] symbolic/x.jl", l), lines)
end

@testset "`broken` in a nested runtests.jl reads the issue from that file" begin
    nested(issue) = "using SafeTestsets\n" * "\n"^40 *
                    "if \"broken\" in GROUPS\n    @safetestset \"N\" include(\"x.jl\")$issue\nend\n"
    for (issue, expected) in (("   # issue #3", 0), ("", 1))
        dir = fixture(merge(
            rt("    @safetestset \"Whole package\" include(\"integration/solve.jl\")" => "    @safetestset \"Whole package\" include(\"integration/runtests.jl\")"),
            Changes("test/integration/solve.jl" => nothing,
                "test/integration/runtests.jl" => nested(issue),
                "test/integration/x.jl" => "using Test\n@test true\n")))
        code, lines = check(dir)
        @test code == 1                 # the nested runtests.jl is a D2 violation
        @test count(l -> occursin("[D10]", l), lines) == expected
    end
end

# The example of the convention itself, verbatim, with its files
const EXAMPLE = """
using SafeTestsets

const GROUPS = isempty(ARGS) ? (Sys.isapple() && Sys.ARCH === :aarch64 ? ["core", "slow", "metal"] : ["core", "slow"]) : ARGS

if "core" in GROUPS
    @safetestset "Aqua" include("quality/aqua.jl")
    @safetestset "ExplicitImports" include("quality/explicit_imports.jl")
    @safetestset "JET" include("quality/jet.jl")
    @safetestset "Options" include("base/options.jl")          # tests src/base/options.jl
    @safetestset "Line searches" include("globalization/linesearch.jl")
end
if "slow" in GROUPS
    @safetestset "Convergence of the RK methods" include("verification/rk_convergence.jl")
end
if "doctests" in GROUPS
    @safetestset "Doctests" include("quality/doctests.jl")
end
if "metal" in GROUPS
    @safetestset "Metal" include("devices/metal.jl")
end
if "broken" in GROUPS
    @safetestset "Old multisymplectic API" include("integrators/old_api.jl")   # issue #NN
end
"""

@testset "the example of the convention passes" begin
    plain = "using Test, Fixture\n@test Fixture.f() == 1\n"
    code, lines = check(fixture(Changes(
        "test/runtests.jl" => replace(EXAMPLE, "#NN" => "#12"),
        "test/base/old_api.jl" => nothing, "test/integration/solve.jl" => nothing,
        "src/globalization/linesearch.jl" => "l() = 1\n", "src/integrators/old.jl" => "o() = 1\n",
        "test/quality/jet.jl" => plain, "test/globalization/linesearch.jl" => plain,
        "test/verification/rk_convergence.jl" => plain, "test/devices/metal.jl" => plain,
        "test/integrators/old_api.jl" => plain)))
    @test code == 0
    @test isempty(lines)
end

@testset "`@test_broken` in a comment is no violation" begin
    code,
    lines = check(fixture(Changes("test/integration/solve.jl" => "using Test, Fixture\n# @test_broken is not used here\n@test Fixture.f() == 1\n")))
    @test code == 0
    @test isempty(lines)
end

@testset "a statement outside the convention is named by its line, not its path" begin
    code,
    lines = check(fixture(rt("using SafeTestsets\n" => "using SafeTestsets\n@testset \"inline\" begin end\n")))
    @test code == 1
    @test length(lines) == 1
    @test occursin("runtests.jl:2: @testset", lines[1])
    @test !occursin("#=", lines[1])
end

@testset "a path with a trailing slash keeps the repository name" begin
    dir = fixture(Changes("test/Project.toml" => nothing))
    code, lines = check(dir * "/")
    @test code == 1
    @test lines == ["$(basename(dir)): [D1] test/Project.toml does not exist"]
end

@testset "a `@testset` in a group gives one line, not two" begin
    code,
    lines = check(fixture(rt("    @safetestset \"Options\" include(\"base/options.jl\")" => "    @testset \"Options\" include(\"base/options.jl\")")))
    @test code == 1
    @test length(lines) == 1
end

@testset "each nested runtests.jl gives its own line" begin
    code, lines = check(fixture(merge(
        rt("    @safetestset \"Whole package\" include(\"integration/solve.jl\")" => "    @safetestset \"A\" include(\"integration/runtests.jl\")\n    @safetestset \"B\" include(\"base/runtests.jl\")"),
        Changes("test/integration/solve.jl" => nothing,
            "test/integration/runtests.jl" => "using Test\n",
            "test/base/runtests.jl" => "using Test\n"))))
    @test code == 1
    @test count(l -> occursin("nested runtests.jl", l), lines) == 2
end

@testset "shared serial runners contribute their entries once" begin
    dir = fixture(Changes(
        "test/runtests.jl" => "include(\"base/runtests.jl\")\ninclude(\"integration/runtests.jl\")\n",
        "test/base/runtests.jl" => "include(\"../shared/runtests.jl\")\n",
        "test/integration/runtests.jl" => "include(\"../shared/./runtests.jl\")\n",
        "test/shared/runtests.jl" => "include(\"../base/options.jl\")\n"))
    Lout = L.layout(dir)
    @test Lout.scan_error === nothing
    @test length(Lout.nested) == 3
    @test only(Lout.entries).path == joinpath(dir, "test", "base", "options.jl")
    if !Sys.iswindows()
        symlink(joinpath(dir, "test", "shared"), joinpath(dir, "test", "alias"))
        open(io -> println(io, "include(\"alias/runtests.jl\")"), joinpath(dir, "test", "runtests.jl"), "a")
        @test only(L.layout(dir).entries).path == only(Lout.entries).path
    end
end

@testset "serial runner scan refuses cycles and exhausted budgets" begin
    cyclic = fixture(Changes("test/runtests.jl" => "include(\"./runtests.jl\")\n"))
    code, lines = check(cyclic)
    @test code == 1
    @test any(l -> endswith(l, "[D2] runtests.jl: cyclic runtests.jl include"), lines)

    many = Changes("test/runner$i/runtests.jl" => "" for i in 1:L.MAX_RUNNER_FILES)
    many["test/runtests.jl"] =
        join(("include(\"runner$i/runtests.jl\")\n" for i in 1:L.MAX_RUNNER_FILES))
    @test occursin("exceeds $(L.MAX_RUNNER_FILES) files", L.layout(fixture(many)).scan_error)

    # Neither source alone is above the budget; the limit applies to their total.
    padding = "#" * "x"^(L.MAX_RUNNER_BYTES ÷ 2) * "\n"
    large = fixture(Changes(
        "test/runtests.jl" => padding * "include(\"base/runtests.jl\")\n",
        "test/base/runtests.jl" => padding))
    @test occursin("exceeds $(L.MAX_RUNNER_BYTES) source bytes", L.layout(large).scan_error)
end

@testset "an `include` of a path that is not a literal" begin
    code,
    lines = check(fixture(rt("include(\"integration/solve.jl\")" => "include(joinpath(\"integration\", \"solve.jl\"))")))
    @test code == 1
    @test any(
        l -> occursin("[D2] runtests.jl:9: `include` of a path that is not a literal", l),
        lines)
    # the file it names is then not reached, which D8 reports
    @test all(l -> occursin("[D2]", l) || occursin("[D8] integration/solve.jl", l), lines)
end

@testset "each non-literal `include` gives its own line, with its file and line" begin
    code, lines = check(fixture(merge(
        rt("include(\"integration/solve.jl\")" => "include(\"integration/runtests.jl\")"),
        Changes("test/integration/solve.jl" => nothing,
            "test/integration/runtests.jl" => "using Test\ninclude(joinpath(@__DIR__, \"a.jl\"))\n\ninclude(string(\"b\", \".jl\"))\n"))))
    @test code == 1
    nonliteral = filter(l -> occursin("not a literal", l), lines)
    @test length(nonliteral) == 2
    @test any(l -> occursin("[D2] integration/runtests.jl:2: `include`", l), nonliteral)
    @test any(l -> occursin("[D2] integration/runtests.jl:4: `include`", l), nonliteral)
end

@testset "a repository without Project.toml does not stop the next one" begin
    out = IOBuffer()
    a, b = fixture(Changes("Project.toml" => nothing)), fixture()
    code = run(pipeline(
        ignorestatus(`$(Base.julia_cmd()) --startup-file=no $SCRIPT --check $a $b`);
        stdout = out, stderr = devnull)).exitcode
    lines = filter(!isempty, split(String(take!(out)), '\n'))
    @test code == 1
    @test length(lines) == 1 && occursin("[D1] Project.toml does not exist", lines[1])
end

const PLAIN = "const GROUPS = isempty(ARGS) ? [\"core\", \"slow\"] : ARGS\n"
const PLATFORM = "const GROUPS = isempty(ARGS) ? (Sys.isapple() && Sys.ARCH === :aarch64 ? [\"core\", \"slow\", \"metal\"] : [\"core\", \"slow\"]) : ARGS\n"
const DEVICE_TEST = "using Test, Fixture\n@test Fixture.f() == 1\n"
# test/devices/metal.jl in the form of the convention: the device skip, with no issue
const DEVICE_SKIP = "using Test, Metal, Fixture\nif Metal.functional()\n    @test Fixture.f() == 1\nelse\n    @test_skip Metal.functional()\nend\n"

"The fixture with the GROUPS line `groups`, a group `g` and its file `test/devices/<g>.jl`."
function device(groups, file = DEVICE_TEST; g = "metal")
    group = "if \"$g\" in GROUPS\n    @safetestset \"Device\" include(\"devices/$g.jl\")\nend\n"
    merge(
        rt(PLAIN => groups, "if \"broken\" in GROUPS" => group * "if \"broken\" in GROUPS"),
        Changes("test/devices/$g.jl" => file))
end

"The parallel fixture with the GROUPS line `groups`, a group `g` and its file `test/devices/<g>.jl`."
function pdevice(groups, file = DEVICE_TEST; g = "metal")
    group = "    \"$g\" => [\n        \"Device\" => \"devices/$g.jl\",\n    ],\n"
    merge(prt(PPLAIN => groups, PBROKEN => group * PBROKEN), Changes("test/devices/$g.jl" => file))
end

const NOT_PLATFORM = "[D5] GROUPS is not the platform form"
const NO_METAL = "[D5] GROUPS has the platform form, and the repository has no `metal` group"
const SKIP_NO_ISSUE = "has `@test_skip` with no issue on its line"

# (what, change, the text of its one violation, or nothing for no violation)
const DEVICE_CASES = [
    ("(a) a `metal` group and the platform line", device(PLATFORM), nothing),
    ("(b) a `metal` group and the plain line", device(PLAIN), NOT_PLATFORM),
    ("(c) no `metal` group and the platform line", rt(PLAIN => PLATFORM), NO_METAL),
    ("(d) no `metal` group and the plain line", Changes(), nothing),
    ("(e) the device skip in test/devices/metal.jl with no issue",
        device(PLATFORM, DEVICE_SKIP), nothing),
    ("(f) `@test_skip Metal.functional()` with no issue outside test/devices/",
        Changes("test/integration/solve.jl" => "using Test, Fixture\n@test_skip Metal.functional()\n"),
        "[D7] integration/solve.jl:2 $SKIP_NO_ISSUE"),
    ("(g) `@test_skip other()` with no issue in test/devices/metal.jl",
        device(PLATFORM, "using Test, Fixture\n@test_skip other()\n"),
        "[D7] devices/metal.jl:2 $SKIP_NO_ISSUE"),
    ("a reordered condition of the platform line",
        device(replace(PLATFORM,
            "Sys.isapple() && Sys.ARCH === :aarch64" => "Sys.ARCH === :aarch64 && Sys.isapple()")),
        NOT_PLATFORM),
    ("a `cuda` group and the plain line", device(PLAIN; g = "cuda"), nothing),
    ("a `cuda` group and the platform line", device(PLATFORM; g = "cuda"), NO_METAL),
    ("the device skip of CUDA in test/devices/cuda.jl with no issue",
        device(PLAIN, replace(DEVICE_SKIP, "Metal" => "CUDA"); g = "cuda"), nothing),
    ("the device skip inside a larger expression, with no issue",
        device(PLATFORM, "using Test, Metal\n@test_skip Metal.functional() == true\n"),
        "[D7] devices/metal.jl:2 $SKIP_NO_ISSUE"),
    ("`@test_skip` of another module's `functional()` in test/devices/, with no issue",
        device(PLATFORM, "using Test, Fixture\n@test_skip Fixture.functional()\n"),
        "[D7] devices/metal.jl:2 $SKIP_NO_ISSUE"),
    ("`@test_skip CUDA.functional(true)` in test/devices/cuda.jl, with no issue",
        device(PLAIN, "using Test, CUDA\n@test_skip CUDA.functional(true)\n"; g = "cuda"),
        "[D7] devices/cuda.jl:2 $SKIP_NO_ISSUE"),
    ("the device skip with a keyword in test/devices/metal.jl, with no issue",
        device(PLATFORM, "using Test, Metal\n@test_skip Metal.functional() skip = true\n"),
        "[D7] devices/metal.jl:2 $SKIP_NO_ISSUE"),
    ("the device skip in test/devices.jl, outside test/devices/, with no issue",
        merge(
            rt(AQUA_LINE =>
                AQUA_LINE * "    @safetestset \"Devices\" include(\"devices.jl\")\n"),
            Changes(
                "test/devices.jl" => "using Test, Metal\n@test_skip Metal.functional()\n",
                "src/devices.jl" => "d() = 1\n")),
        "[D7] devices.jl:2 $SKIP_NO_ISSUE"),
    ("the parallel form: a `metal` group and the platform line",
        pdevice(PPLATFORM, DEVICE_SKIP), nothing),
    ("the parallel form: a `metal` group and the plain line", pdevice(PPLAIN), NOT_PLATFORM),
    ("the parallel form: no `metal` group and the platform line", prt(PPLAIN => PPLATFORM),
        NO_METAL),
    ("the parallel form: a `cuda` group and the plain line", pdevice(PPLAIN; g = "cuda"), nothing),
    ("the parallel form: the platform line of the serial form",
        pdevice(PLATFORM), NOT_PLATFORM),
    ("the parallel form: a reordered condition of the platform line",
        pdevice(replace(PPLATFORM,
            "Sys.isapple() && Sys.ARCH === :aarch64" => "Sys.ARCH === :aarch64 && Sys.isapple()")),
        NOT_PLATFORM)
]

@testset "the platform GROUPS line and the device skip" begin
    @testset "$what" for (what, change, text) in DEVICE_CASES
        code, lines = check(fixture(change))
        if text === nothing
            @test code == 0
            @test isempty(lines)
        else
            @test code == 1
            @test length(lines) == 1
            @test occursin(text, only(lines))
        end
    end
end

const GROUPED_LINE = "const GROUPS = isempty(ARGS) ? [\"core\", \"slow\", \"long\"] : ARGS\n"
const GROUPED_TOML = "# The test groups that CI runs as separate jobs.\ngroups = [\"core\", \"slow\", \"long\"]\n"

"""
The fixture with a test/ci-groups.toml of the text `toml` (`nothing` for none), the GROUPS line
`line`, an `if` of `slow`, and an `if` of the group `g` that holds test/integration/long.jl; with
`metal`, a `metal` group too.
"""
function grouped(; toml = GROUPED_TOML, line = GROUPED_LINE, g = "long", metal = false)
    group = "if \"slow\" in GROUPS\n    @safetestset \"Slow\" include(\"integration/slow.jl\")\nend\n" *
            "if \"$g\" in GROUPS\n    @safetestset \"Long\" include(\"integration/long.jl\")\nend\n"
    device = "if \"metal\" in GROUPS\n    @safetestset \"Device\" include(\"devices/metal.jl\")\nend\n"
    merge(
        rt(PLAIN => line, "if \"doctests\" in GROUPS" => group * "if \"doctests\" in GROUPS",
            "if \"broken\" in GROUPS" => (metal ? device : "") * "if \"broken\" in GROUPS"),
        Changes("test/integration/long.jl" => "using Test, Fixture\n@test Fixture.f() == 1\n",
            "test/integration/slow.jl" => "using Test, Fixture\n@test Fixture.f() == 1\n",
            "test/ci-groups.toml" => toml),
        metal ? Changes("test/devices/metal.jl" => DEVICE_TEST) : Changes())
end

const NOT_GROUPED = "[D5] GROUPS is not `isempty(ARGS) ? [\"core\", \"slow\", \"long\"] : ARGS`"

# (what, change, the texts of its violations, in order; empty for no violation)
const CI_GROUP_CASES = [
    ("a group file, its GROUPS line and an `if` per group", grouped(), String[]),
    ("a group file with the platform line and a `metal` group",
        grouped(line = replace(PLATFORM, "\"slow\"" => "\"slow\", \"long\""), metal = true),
        String[]),
    ("a group file and the platform line of `core` and `slow` only, with a `metal` group",
        grouped(line = PLATFORM, metal = true),
        ["[D5] GROUPS is not the platform form, `isempty(ARGS) ? (Sys.isapple() && Sys.ARCH === :aarch64 ? [\"core\", \"slow\", \"long\", \"metal\"] : [\"core\", \"slow\", \"long\"]) : ARGS`"]),
    ("a group outside the convention without a group file", grouped(toml = nothing),
        ["[D5] GROUPS is not `isempty(ARGS) ? [\"core\", \"slow\"] : ARGS`",
            "[D5] group \"long\" is not one of core, slow, doctests, metal, cuda, broken"]),
    ("a group file and the plain GROUPS line", grouped(line = PLAIN), [NOT_GROUPED]),
    ("a group file and GROUPS in another order",
        grouped(line = "const GROUPS = isempty(ARGS) ? [\"core\", \"long\", \"slow\"] : ARGS\n"),
        [NOT_GROUPED]),
    ("a group of the group file without an `if`",
        grouped(toml = "groups = [\"core\", \"slow\", \"long\", \"huge\"]\n",
            line = "const GROUPS = isempty(ARGS) ? [\"core\", \"slow\", \"long\", \"huge\"] : ARGS\n"),
        ["[ci-groups] group \"huge\" of test/ci-groups.toml has no `if` in runtests.jl"]),
    ("an `if` of a group that the group file does not list", grouped(g = "huge"),
        ["[D5] group \"huge\" is not one of core, slow, doctests, metal, cuda, broken, long",
            "[ci-groups] group \"long\" of test/ci-groups.toml has no `if` in runtests.jl"]),
    ("a group file without `slow`",
        grouped(toml = "groups = [\"core\", \"long\"]\n",
            line = "const GROUPS = isempty(ARGS) ? [\"core\", \"long\"] : ARGS\n"),
        ["[ci-groups] test/ci-groups.toml does not list the group \"slow\""]),
    ("a group file with a group that runs in a job of its own",
        grouped(toml = "groups = [\"core\", \"slow\", \"long\", \"doctests\"]\n",
            line = "const GROUPS = isempty(ARGS) ? [\"core\", \"slow\", \"long\", \"doctests\"] : ARGS\n"),
        ["[ci-groups] group \"doctests\" is in test/ci-groups.toml, and it runs outside the CI test jobs"]),
    ("a group file with a name that is not lower-case letters and digits",
        grouped(toml = "groups = [\"core\", \"slow\", \"Long\"]\n",
            line = "const GROUPS = isempty(ARGS) ? [\"core\", \"slow\", \"Long\"] : ARGS\n", g = "Long"),
        ["[ci-groups] group \"Long\" of test/ci-groups.toml is not lower-case letters and digits"]),
    ("a group file with a group twice",
        grouped(toml = "groups = [\"core\", \"slow\", \"long\", \"long\"]\n",
            line = "const GROUPS = isempty(ARGS) ? [\"core\", \"slow\", \"long\", \"long\"] : ARGS\n"),
        ["[ci-groups] group \"long\" is in test/ci-groups.toml more than once"]),
    ("a group file with another key", grouped(toml = GROUPED_TOML * "jobs = 3\n"),
        ["[ci-groups] test/ci-groups.toml has the key `jobs`; it has `groups`, `workflows`, `split` and `once` only"]),
    ("a group file with `split = false` and `once`",
        grouped(toml = GROUPED_TOML * "split = false\nonce = [\"long\"]\n"), String[]),
    ("a group file with `split = true`", grouped(toml = GROUPED_TOML * "split = true\n"),
        String[]),
    ("a group file with `slow` in `once`", grouped(toml = GROUPED_TOML * "once = [\"slow\"]\n"),
        String[]),
    ("a group file with an empty `once`", grouped(toml = GROUPED_TOML * "once = []\n"),
        String[]),
    ("a group file whose `split` is text", grouped(toml = GROUPED_TOML * "split = \"false\"\n"),
        ["[ci-groups] `split` of test/ci-groups.toml is not true or false"]),
    ("a group file with `core` in `once`",
        grouped(toml = GROUPED_TOML * "once = [\"core\", \"long\"]\n"),
        ["[ci-groups] group \"core\" of `once` in test/ci-groups.toml runs on every CI job; `once` never holds core"]),
    ("a group file whose `once` names a group that `groups` does not list",
        grouped(toml = GROUPED_TOML * "once = [\"huge\"]\n"),
        ["[ci-groups] group \"huge\" of `once` in test/ci-groups.toml is not in `groups`"]),
    ("a group file with a group twice in `once`",
        grouped(toml = GROUPED_TOML * "once = [\"long\", \"long\"]\n"),
        ["[ci-groups] group \"long\" is in `once` of test/ci-groups.toml more than once"]),
    ("a group file whose `once` is text", grouped(toml = GROUPED_TOML * "once = \"long\"\n"),
        ["[ci-groups] `once` of test/ci-groups.toml is not a list of group names"]),
    ("a group file whose `once` holds a number", grouped(toml = GROUPED_TOML * "once = [1]\n"),
        ["[ci-groups] `once` of test/ci-groups.toml is not a list of group names"]),
    ("a group file whose groups are no list of names, with a `once`",
        grouped(toml = "groups = \"core\"\nonce = [\"huge\"]\nsplit = 1\n"),
        ["[ci-groups] test/ci-groups.toml has no `groups` list of names",
            "[D5] GROUPS is not `isempty(ARGS) ? [\"core\", \"slow\"] : ARGS`",
            "[D5] group \"long\" is not one of core, slow, doctests, metal, cuda, broken"]),
    ("a group file whose workflows name an extra workflow file",
        merge(grouped(toml = GROUPED_TOML * "workflows = [\"Metal.yml\"]\n"),
            Changes(".github/workflows/Metal.yml" => "name: Metal\n")),
        String[]),
    ("a group file whose workflows name a file that does not exist",
        grouped(toml = GROUPED_TOML * "workflows = [\"Metal.yml\"]\n"),
        ["[ci-groups] workflow \"Metal.yml\" of test/ci-groups.toml is not in .github/workflows/"]),
    ("a group file whose workflows name the installed CI.yml",
        merge(grouped(toml = GROUPED_TOML * "workflows = [\"CI.yml\"]\n"),
            Changes(".github/workflows/CI.yml" => "name: CI\n")),
        ["[ci-groups] workflow \"CI.yml\" of test/ci-groups.toml is not an extra workflow file name"]),
    ("a group file whose workflows name the installed CI.yml in lower case",
        merge(grouped(toml = GROUPED_TOML * "workflows = [\"ci.yml\"]\n"),
            Changes(".github/workflows/ci.yml" => "name: CI\n")),
        ["[ci-groups] workflow \"ci.yml\" of test/ci-groups.toml is not an extra workflow file name"]),
    ("a group file whose workflows name the installed Downgrade.yml",
        merge(grouped(toml = GROUPED_TOML * "workflows = [\"Downgrade.yml\"]\n"),
            Changes(".github/workflows/Downgrade.yml" => "name: Downgrade\n")),
        ["[ci-groups] workflow \"Downgrade.yml\" of test/ci-groups.toml is not an extra workflow file name"]),
    ("a group file whose workflows are no list", grouped(toml = GROUPED_TOML * "workflows = \"Metal.yml\"\n"),
        ["[ci-groups] `workflows` of test/ci-groups.toml is not a list of file names"]),
    ("a group file whose groups are no list of names", grouped(toml = "groups = \"core\"\n"),
        ["[ci-groups] test/ci-groups.toml has no `groups` list of names",
            "[D5] GROUPS is not `isempty(ARGS) ? [\"core\", \"slow\"] : ARGS`",
            "[D5] group \"long\" is not one of core, slow, doctests, metal, cuda, broken"]),
    ("a group file that is not TOML", grouped(toml = "groups = [\n"),
        ["[ci-groups] test/ci-groups.toml does not parse as TOML",
            "[D5] GROUPS is not `isempty(ARGS) ? [\"core\", \"slow\"] : ARGS`",
            "[D5] group \"long\" is not one of core, slow, doctests, metal, cuda, broken"])
]

"""
The parallel fixture with a test/ci-groups.toml of the text `toml`, the GROUPS line `line`, and a
group in TESTS for each of `groups`, which holds test/integration/<group>.jl.
"""
function pgrouped(; toml = GROUPED_TOML,
        line = "const GROUPS = isempty(SELECTED) ? [\"core\", \"slow\", \"long\"] : SELECTED\n",
        groups = ["slow", "long"])
    block = join("    \"$g\" => [\n        \"$(uppercasefirst(g))\" => \"integration/$g.jl\",\n    ],\n"
                 for g in groups)
    merge(prt(PPLAIN => line, "    \"doctests\" => [" => block * "    \"doctests\" => ["),
        Changes("test/integration/$g.jl" => "using Test, Fixture\n@test Fixture.f() == 1\n"
                for g in groups),
        Changes("test/ci-groups.toml" => toml))
end

push!(CI_GROUP_CASES,
    ("the parallel form: a group file, its GROUPS line and a group of TESTS per group",
        pgrouped(), String[]),
    ("the parallel form: a group of the group file that is no group of TESTS",
        pgrouped(groups = ["slow"]),
        ["[ci-groups] group \"long\" of test/ci-groups.toml has no group in TESTS"]),
    ("the parallel form: a group file and the plain GROUPS line", pgrouped(line = PPLAIN),
        ["[D5] GROUPS is not `isempty(SELECTED) ? [\"core\", \"slow\", \"long\"] : SELECTED`"]),
    ("the parallel form: a group of TESTS that the group file does not list",
        pgrouped(groups = ["slow", "long", "huge"]),
        ["[D5] group \"huge\" is not one of core, slow, doctests, metal, cuda, broken, long"]))

@testset "test/ci-groups.toml" begin
    @testset "$what" for (what, change, texts) in CI_GROUP_CASES
        code, lines = check(fixture(change))
        @test code == (isempty(texts) ? 0 : 1)
        @test length(lines) == length(texts)
        @test all(occursin.(texts, lines))
    end
end

@testset "CI_GROUP_NAME rejects a trailing newline" begin
    @test occursin(L.CI_GROUP_NAME, "training")
    @test !occursin(L.CI_GROUP_NAME, "training\n")
    dir = fixture(Changes("test/ci-groups.toml" => "groups = [\"core\", \"slow\", \"training\\n\"]\n"))
    _, problems = L.ci_groups(dir)
    @test any(
        p -> occursin("group \"training\n\" of test/ci-groups.toml is not lower-case letters and digits", p),
        problems)
    @test any(
        v -> occursin("[ci-groups] group \"training\n\" of test/ci-groups.toml is not lower-case letters and digits", v),
        L.violations(dir))
    code, lines = check(dir)
    @test code == 1
    @test occursin(
        "[ci-groups] group \"training\n\" of test/ci-groups.toml is not lower-case letters and digits",
        join(lines, "\n"))
end

# (what, the text of test/ci-groups.toml or `nothing` for none, the `(split, once)` of `ci_options`)
const CI_OPTION_CASES = [
    ("no group file", nothing, (true, String[])),
    ("neither key", GROUPED_TOML, (true, String[])),
    ("split = false", GROUPED_TOML * "split = false\n", (false, String[])),
    ("split = true", GROUPED_TOML * "split = true\n", (true, String[])),
    ("once = [\"long\"]", GROUPED_TOML * "once = [\"long\"]\n", (true, ["long"])),
    ("two groups in once", GROUPED_TOML * "once = [\"slow\", \"long\"]\n",
        (true, ["slow", "long"])),
    ("both keys", GROUPED_TOML * "split = false\nonce = [\"long\"]\n", (false, ["long"])),
    ("an empty once", GROUPED_TOML * "once = []\n", (true, String[])),
    # a value not in form gives the default, and `ci_groups` reports it
    ("split is text", GROUPED_TOML * "split = \"false\"\n", (true, String[])),
    ("core in once", GROUPED_TOML * "split = false\nonce = [\"core\", \"long\"]\n",
        (false, String[])),
    ("a group of once outside groups", GROUPED_TOML * "once = [\"huge\"]\n", (true, String[])),
    ("a group twice in once", GROUPED_TOML * "once = [\"long\", \"long\"]\n", (true, String[])),
    ("once is text", GROUPED_TOML * "once = \"long\"\n", (true, String[])),
    ("once holds a number", GROUPED_TOML * "once = [1]\n", (true, String[])),
    # `once` means nothing without a `groups` in form; `split` stands on its own
    ("groups is text", "groups = \"core\"\nsplit = false\nonce = [\"long\"]\n", (false, String[])),
    ("a group file that is not TOML", "groups = [\n", (true, String[]))
]

@testset "ci_options" begin
    @testset "$what" for (what, toml, (split, once)) in CI_OPTION_CASES
        dir = fixture(Changes("test/ci-groups.toml" => toml))
        got = L.ci_options(dir)
        @test got isa Tuple{Bool, Vector{String}}
        @test got == (split, once)
    end
end

@testset "ci_groups, ci_workflows, ci_once and ci_options infer concrete Vector{String} lists" begin
    dir = fixture(Changes(
        "test/ci-groups.toml" => GROUPED_TOML * "workflows = [\"Metal.yml\"]\nonce = [\"long\"]\n",
        ".github/workflows/Metal.yml" => "name: Metal\n"))
    toml = L.TOML.parsefile(joinpath(dir, "test", "ci-groups.toml"))
    @test only(Base.return_types(L.ci_groups, (String,))) ==
          Union{Tuple{Nothing, Vector{String}}, Tuple{Vector{String}, Vector{String}}}
    @test only(Base.return_types(L.ci_workflows, (String, Dict{String, Any}))) ==
          Tuple{Vector{String}, Vector{String}}
    @test only(Base.return_types(L.ci_once, (Dict{String, Any}, Vector{String}))) ==
          Tuple{Vector{String}, Vector{String}}
    @test only(Base.return_types(L.ci_options, (String,))) ==
          Tuple{Bool, Vector{String}}
    gs, probs = @inferred Union{Tuple{Nothing, Vector{String}}, Tuple{Vector{String}, Vector{String}}} L.ci_groups(dir)
    @test gs == ["core", "slow", "long"] && isempty(probs)
    @test (@inferred L.ci_workflows(dir, toml)) == (["Metal.yml"], String[])
    @test (@inferred L.ci_once(toml, gs)) == (["long"], String[])
    @test (@inferred L.ci_options(dir)) == (true, ["long"])
end

@testset "tests_table reads the parsed runtests.jl" begin
    table = L.tests_table(Meta.parseall(PARALLEL))
    @test first.(table) == ["core", "doctests", "broken"]
    @test last(only(last(table[2]))) == "quality/doctests.jl"
    # no TESTS, and a TESTS that is not a literal, give nothing, never an empty table
    @test L.tests_table(Meta.parseall(RUNTESTS)) === nothing
    parallel(change) = Meta.parseall(replace(PARALLEL, change))
    @test L.tests_table(parallel("const TESTS = [" => "const TESTS = TABLE = [")) === nothing
    @test L.tests_table(parallel("\"core\" => [" => "CORE => [")) === nothing
    @test L.tests_table(Meta.parseall("const TESTS = []\n")) == []
end

@testset "tests_lines reports the label's line for a multiline prefix pair" begin
    dir = fixture(prt(
        "        \"Old API\" => \"base/old_api.jl\",   # issue #12\n" =>
        "        (=>)(\n            \"Old API\", \"base/old_api.jl\"),   # issue #12\n"))
    lines = L.tests_lines(joinpath(dir, "test", "runtests.jl"))
    @test lines == [6, 7, 8, 9, 12, 16]
    # D10 reads the label's line (16), which holds `# issue #12`, not the `=>` line (15).
    code, out = check(dir)
    @test code == 0
    @test isempty(out)
    # Moving `# issue #12` to the `=>` line (15) leaves line 16 without an issue, so D10 fails.
    dir_bad = fixture(prt(
        "        \"Old API\" => \"base/old_api.jl\",   # issue #12\n" =>
        "        (=>)(   # issue #12\n            \"Old API\", \"base/old_api.jl\"),\n"))
    code_bad, out_bad = check(dir_bad)
    @test code_bad == 1
    @test length(out_bad) == 1
    @test endswith(only(out_bad), ": [D10] base/old_api.jl is in `broken` with no issue on its line")
end

@testset "a nested runtests.jl is not checked for the platform line" begin
    nested(groups) = merge(
        rt("include(\"integration/solve.jl\")" => "include(\"integration/runtests.jl\")"),
        Changes("test/integration/solve.jl" => nothing,
            "test/integration/runtests.jl" => "using SafeTestsets\n" * groups))
    _, plain = check(fixture(nested(PLAIN)))
    _, platform = check(fixture(nested(PLATFORM)))
    @test !isempty(plain)
    # the lines name the fixture's directory, which differs between the two
    strip_repo(ls) = sort([replace(l, r"^[^:]*: " => "") for l in ls])
    @test strip_repo(plain) == strip_repo(platform)
end

@testset "D9 names the group of test/quality/doctests.jl, which is not doctests" begin
    cases = ("slow" => rt(DOCTESTS_GROUP => DOCTESTS_SLOW), "core" => DOCTESTS_IN_CORE)
    for (g, change) in cases
        code, lines = check(fixture(change))
        @test code == 1
        @test length(lines) == 1
        @test endswith(only(lines),
            ": [D9] test/quality/doctests.jl is in group \"$g\", not \"doctests\"")
    end
end

@testset "D3 reports a top-level test file with no src/<name>.jl of that exact name" begin
    message = ": [D3] top.jl is at the top level of test/ and mirrors no src/top.jl"
    code, lines = check(fixture(TOP_LISTED))
    @test code == 1
    @test length(lines) == 1
    @test endswith(only(lines), message)
    # an unlisted top-level file is a D8 violation and a D3 violation
    code, lines = check(fixture(Changes("test/top.jl" => "using Test\n@test true\n")))
    @test code == 1
    @test length(lines) == 2
    @test any(l -> endswith(l, ": [D8] top.jl is not listed in runtests.jl"), lines)
    @test any(l -> endswith(l, message), lines)
    # the name of the source file differs in case only
    code, lines = check(fixture(merge(
        rt(AQUA_LINE => AQUA_LINE * "    @safetestset \"Lower\" include(\"fixture.jl\")\n"),
        Changes("test/fixture.jl" => "using Test, Fixture\n@test Fixture.f() == 1\n"))))
    @test code == 1
    @test length(lines) == 1
    @test endswith(only(lines),
        ": [D3] fixture.jl is at the top level of test/ and mirrors no src/fixture.jl")
end

@testset "one violation of rule $rule" for (rule, change) in MUTATIONS
    code, lines = check(fixture(change))
    @test code == 1
    @test !isempty(lines)
    @test all(l -> occursin("[$rule]", l), lines)
end

# (what, change, the texts of its violations; each text ends one line)
const PARALLEL_CASES = [
    ("TESTS is a chained assignment", prt("const TESTS = [" => "const TESTS = TABLE = ["),
        ["[D2] runtests.jl:4: TESTS is not a literal vector of `\"<group>\" => [\"<label>\" => \"<path>\", ...]` pairs"]),
    ("no TESTS", prt("const TESTS = [" => "const TABLE = ["),
        ["[D2] runtests.jl:4: const is not a statement of the parallel form",
            "[D2] runtests.jl does not define TESTS"]),
    ("a group with no file", prt(PBROKEN => "    \"slow\" => [],\n" * PBROKEN),
        ["[D2] runtests.jl:4: group \"slow\" of TESTS has no file"]),
    ("a group twice",
        prt("        \"Whole package\"" => "    ],\n    \"core\" => [\n        \"Whole package\""),
        ["[D2] group \"core\" is in TESTS more than once"]),
    ("no group core", prt("\"core\" => [" => "\"slow\" => ["),
        ["[D2] TESTS has no group \"core\"",
            "[D4] test/quality/explicit_imports.jl is in group \"slow\", not \"core\""]),
    ("retries = 2", prt("retries = 0," => "retries = 2,"),
        ["[D2] runtests.jl:25: call is not a statement of the parallel form",
            "[D2] runtests.jl has no `runtests(Fixture, filter(startswith(\"--\"), ARGS);` of the parallel form"]),
    ("using SafeTestsets beside using ParallelTestRunner",
        prt("using ParallelTestRunner\n" => "using ParallelTestRunner\nusing SafeTestsets\n"),
        ["[D2] runtests.jl:2: `using SafeTestsets` is of the serial form, in a runtests.jl of the parallel form"]),
    ("an `if` of a group in the parallel form",
        prt(PRUNTESTS => "if \"core\" in GROUPS\nend\n" * PRUNTESTS),
        ["[D2] runtests.jl:25: `if \"core\" in GROUPS` is of the serial form, in a runtests.jl of the parallel form"]),
    ("a statement out of its order",
        prt("using ParallelTestRunner\nusing Fixture\n" => "using Fixture\nusing ParallelTestRunner\n"),
        ["[D2] runtests.jl:2: using is out of the order of the parallel form"]),
    ("a statement after one that follows it in the template",
        prt("using Fixture\n\n" => "\n", "const SELECTED" => "using Fixture\nconst SELECTED"),
        ["[D2] runtests.jl:18: using is out of the order of the parallel form"]),
    ("a statement twice", prt("using Fixture\n" => "using Fixture\nusing Fixture\n"),
        ["[D2] runtests.jl:3: using is repeated"]),
    ("GROUPS twice", prt(PPLAIN => PPLAIN * PPLAIN),
        ["[D5] runtests.jl:21: GROUPS is defined again"]),
    ("no GROUPS", prt(PPLAIN => ""), ["[D5] runtests.jl does not define GROUPS"]),
    ("GROUPS from ARGS",
        prt(PPLAIN => "const GROUPS = isempty(ARGS) ? [\"core\", \"slow\"] : ARGS\n"),
        ["[D5] GROUPS is not `isempty(SELECTED) ? [\"core\", \"slow\"] : SELECTED`"]),
    ("a nested runtests.jl",
        merge(prt("integration/solve.jl" => "integration/runtests.jl"),
            Changes("test/integration/solve.jl" => nothing,
                "test/integration/runtests.jl" => "using Test, Fixture\n@test Fixture.f() == 1\n")),
        ["[D2] runtests.jl includes a nested runtests.jl: integration/runtests.jl"]),
    ("a label twice", prt("\"Whole package\"" => "\"Options\""),
        ["[label] the label \"Options\" is used more than once"]),
    ("an interpolated label", prt("\"Whole package\"" => "\"Whole \$(1) package\""),
        ["[label] the label \"Whole \$(1) package\" is not a plain string"]),
    ("a path in two groups",
        prt(PBROKEN => "    \"slow\" => [\n        \"Again\" => \"base/options.jl\",\n    ],\n" * PBROKEN),
        ["[D8] base/options.jl is listed more than once"]),
    ("a broken file with its issue on the line of its group",
        prt("   # issue #12" => "", PBROKEN => "    \"broken\" => [   # issue #12\n"),
        ["[D10] base/old_api.jl is in `broken` with no issue on its line"]),
    ("a statement that the parser warns about",
        Changes("test/runtests.jl" => PARALLEL * "try nothing finally nothing catch end\n"),
        ["[D2] runtests.jl:33: try is not a statement of the parallel form"]),
    ("the two `using` joined by `;`",
        prt("using ParallelTestRunner\nusing Fixture\n" => "using ParallelTestRunner; using Fixture\n"),
        ["[D2] runtests.jl:1: toplevel is not a statement of the parallel form",
            "[D2] runtests.jl has no `using ParallelTestRunner` of the parallel form",
            "[D2] runtests.jl has no `using Fixture` of the parallel form"])
]

@testset "the parallel form names the package of Project.toml" begin
    other = Changes("Project.toml" =>
        replace(ROOT_PROJECT, "name = \"Fixture\"" => "name = \"Other\""))
    code, lines = check(fixture(merge(other,
        prt("using Fixture\n" => "using Other\n", PRUNTESTS =>
            replace(PRUNTESTS, "Fixture" => "Other")))))
    @test code == 0
    @test isempty(lines)
    code, lines = check(fixture(merge(other, prt())))
    @test code == 1
    @test any(l -> endswith(l, ": [D2] runtests.jl has no `using Other` of the parallel form"), lines)
end

@testset "the parallel form: a Project.toml with no name" begin
    code, lines = check(fixture(merge(prt(),
        Changes("Project.toml" => replace(ROOT_PROJECT, "name = \"Fixture\"\n" => "")))))
    @test code == 1
    @test any(l -> endswith(l,
            ": [D2] runtests.jl has the parallel form, and Project.toml names no package for its `using` and `runtests`"),
        lines)
end

@testset "the parallel form is the top-level runtests.jl only" begin
    # a nested runtests.jl in the parallel form is walked as any nested file: its quoted
    # `include` is not a literal
    code, lines = check(fixture(merge(
        rt("include(\"integration/solve.jl\")" => "include(\"integration/runtests.jl\")"),
        Changes("test/integration/solve.jl" => nothing, "test/integration/runtests.jl" => PARALLEL))))
    @test code == 1
    @test any(l -> occursin("[D2] integration/runtests.jl:25: `include` of a path that is not a literal", l),
        lines)
end

@testset "the parallel form: $what" for (what, change, texts) in PARALLEL_CASES
    code, lines = check(fixture(change))
    @test code == 1
    @test length(lines) == length(texts)
    @test all(t -> any(l -> endswith(l, ": " * t), lines), texts)
end

@testset "the parallel form: what is no violation" for change in (
# a `broken` file with its issue on its own line, among several lines
    prt(PBROKEN => PBROKEN * "        \"Old\" => \"base/old.jl\",   # issue #13\n"),
# a formatter's layout and comments: the statements are compared as expressions
    prt("isempty(UNKNOWN) ||\n    error(" => "# stop at an unknown group\nisempty(UNKNOWN) || error(",
        "    retries = 0,\n" => "    retries = 0,   # no retry hides a failure\n"),
# a `slow` group, and a group of the convention outside the defaults
    prt(PBROKEN => "    \"slow\" => [\n        \"Slow\" => \"integration/slow.jl\",\n    ],\n" * PBROKEN))
    files = Changes("test/base/old.jl" => "using Test, Fixture\n@test_broken Fixture.h() == 1   # issue #13\n",
        "test/integration/slow.jl" => "using Test, Fixture\n@test Fixture.f() == 1\n")
    used = Changes(k => v for (k, v) in files if occursin(replace(k, "test/" => ""), change["test/runtests.jl"]))
    code, lines = check(fixture(merge(change, used)))
    @test code == 0
    @test isempty(lines)
end

"""
Run `test/runtests.jl` of the fixture package `dir`, the template of test-layout.jl, with `args`,
with the harness's Julia environment in the load path; return (exit code, output).
"""
function run_template(dir, args...)
    env = get(ENV, "RESEARCH_HARNESS_JULIA",
        joinpath(homedir(), ".local", "share", "research-harness", "julia"))
    cmd = `$(Base.julia_cmd()) --startup-file=no --project=$dir $(joinpath(dir, "test", "runtests.jl")) $args`
    out = IOBuffer()
    code = run(pipeline(ignorestatus(addenv(cmd, "JULIA_LOAD_PATH" => "@:$env:@stdlib"));
        stdout = out, stderr = out)).exitcode
    return code, String(take!(out))
end

@testset "the parallel template runs its groups" begin
    table = """[
        "core" => ["One" => "base/one.jl"],
        "slow" => ["Two" => "integration/two.jl"],
        "flaky" => ["Flaky" => "integration/flaky.jl"],
    ]"""
    dir = mktempdir()
    files = Dict(
        "Project.toml" => "name = \"Fixture\"\nuuid = \"01234567-89ab-cdef-0123-456789abcdef\"\n",
        "src/Fixture.jl" => "module Fixture\nf() = 1\nend\n",
        "test/runtests.jl" => L.parallel_runtests("Fixture", table, "[\"core\", \"slow\"]"),
        "test/base/one.jl" => "using Test, Fixture\n@test Fixture.f() == 1\n",
        "test/integration/two.jl" => "using Test, Fixture\n@test Fixture.f() == 1\n",
        # fails on its first run, and passes on a re-run
        "test/integration/flaky.jl" => "using Test\nmarker = joinpath(@__DIR__, \"ran\")\nfirst_run = !isfile(marker)\ntouch(marker)\n@test !first_run\n")
    for (path, text) in files
        mkpath(dirname(joinpath(dir, path)))
        write(joinpath(dir, path), text)
    end
    # the default groups, core and slow, and not the group flaky
    code, out = run_template(dir)
    @test code == 0
    @test occursin("One", out) && occursin("Two", out) && !occursin("Flaky", out)
    # --jobs=2 goes to the runner, not to the groups
    code, out = run_template(dir, "--jobs=2", "core")
    @test code == 0
    @test occursin("One", out) && !occursin("Two", out)
    # an unknown group stops the run, with the template's message
    code, out = run_template(dir, "nosuch")
    @test code != 0
    @test occursin("no test group nosuch in runtests.jl; its groups are core, slow, flaky", out)
    # a file that fails fails the run, and no retry runs it again
    code, out = run_template(dir, "flaky")
    @test code != 0
    @test isfile(joinpath(dir, "test", "integration", "ran"))
end

@testset "D4: ExplicitImports form and placement" begin
    # valid forms: plain, with ignore lists, with no_implicit_imports = false, and with @test_broken check_*
    for body in (
        "using ExplicitImports, Fixture, Test\ntest_explicit_imports(Fixture)\n",
        "using ExplicitImports, Fixture, Test\ntest_explicit_imports(Fixture;\n    no_implicit_imports = false,\n    all_explicit_imports_are_public = (; ignore = (:foo,)),\n    all_qualified_accesses_are_public = (; ignore = (:bar,)))\n",
        "using ExplicitImports, Fixture, Test\ntest_explicit_imports(Fixture; no_stale_explicit_imports = false)\n@test_broken check_no_stale_explicit_imports(Fixture) === nothing  # issue #4\n",
        "using ExplicitImports, Fixture, Test\ntest_explicit_imports(Fixture; no_stale_explicit_imports = false)\n@test check_no_stale_explicit_imports(Fixture) === nothing broken = true  # issue #4\n")
        code, lines = check(fixture(Changes("test/quality/explicit_imports.jl" => body)))
        @test code == 0
        @test isempty(lines)
    end

    # missing test/quality/explicit_imports.jl is rejected
    code, lines = check(fixture(merge(Changes("test/quality/explicit_imports.jl" => nothing), rt(EI_LINE => ""))))
    @test code == 1
    @test any(l -> occursin("[D4] test/quality/explicit_imports.jl does not exist", l), lines)

    # valid placement in `quality` when test/ci-groups.toml defines `quality`
    quality_cfg = merge(
        Changes(
            "test/ci-groups.toml" => "groups = [\"core\", \"quality\", \"slow\"]\nonce = [\"quality\"]\n"),
        rt("const GROUPS = isempty(ARGS) ? [\"core\", \"slow\"] : ARGS\n" =>
               "const GROUPS = isempty(ARGS) ? [\"core\", \"quality\", \"slow\"] : ARGS\n",
            AQUA_LINE => "",
            EI_LINE => "",
            "if \"doctests\" in GROUPS\n" =>
                "if \"quality\" in GROUPS\n    @safetestset \"Aqua\" include(\"quality/aqua.jl\")\n    @safetestset \"ExplicitImports\" include(\"quality/explicit_imports.jl\")\nend\nif \"slow\" in GROUPS\nend\nif \"doctests\" in GROUPS\n"))
    code, lines = check(fixture(quality_cfg))
    @test code == 0
    @test isempty(lines)

    # ExplicitImports inside aqua.jl is rejected
    code, lines = check(fixture(Changes("test/quality/aqua.jl" =>
        "using Aqua, ExplicitImports, Fixture, Test\nAqua.test_all(Fixture)\ntest_explicit_imports(Fixture)\n")))
    @test code == 1
    @test any(l -> occursin("[D4] test/quality/aqua.jl runs ExplicitImports", l), lines)

    # wrong group: in `slow` when no `quality` group exists
    slow_ei = rt(
        EI_LINE => "",
        "if \"doctests\" in GROUPS\n" =>
            "if \"slow\" in GROUPS\n    @safetestset \"ExplicitImports\" include(\"quality/explicit_imports.jl\")\nend\nif \"doctests\" in GROUPS\n")
    code, lines = check(fixture(slow_ei))
    @test code == 1
    @test any(l -> occursin("[D4] test/quality/explicit_imports.jl is in group \"slow\", not \"core\"", l), lines)

    # wrong group: in `core` when test/ci-groups.toml defines `quality`
    core_when_quality = merge(
        Changes(
            "test/ci-groups.toml" => "groups = [\"core\", \"quality\", \"slow\"]\nonce = [\"quality\"]\n"),
        rt("const GROUPS = isempty(ARGS) ? [\"core\", \"slow\"] : ARGS\n" =>
               "const GROUPS = isempty(ARGS) ? [\"core\", \"quality\", \"slow\"] : ARGS\n",
            AQUA_LINE => "",
            "if \"doctests\" in GROUPS\n" =>
                "if \"quality\" in GROUPS\n    @safetestset \"Aqua\" include(\"quality/aqua.jl\")\nend\nif \"slow\" in GROUPS\nend\nif \"doctests\" in GROUPS\n"))
    code, lines = check(fixture(core_when_quality))
    @test code == 1
    @test any(l -> occursin("[D4] test/quality/explicit_imports.jl is in group \"core\", not \"quality\"", l), lines)

    # missing ExplicitImports in test/Project.toml [deps]
    no_dep = tp("ExplicitImports = \"7d51a73a-1435-4ff3-83d9-f097790105c7\"\n" => "",
        "ExplicitImports = \"1.15\"\n" => "")
    code, lines = check(fixture(no_dep))
    @test code == 1
    @test any(l -> occursin("[D4] test/quality/explicit_imports.jl exists and test/Project.toml does not list ExplicitImports in [deps]", l), lines)

    # standalone check_* calls (including broadcast) instead of test_explicit_imports
    code, lines = check(fixture(Changes("test/quality/explicit_imports.jl" =>
        "using ExplicitImports, Fixture, Test\n@test check_no_implicit_imports(Fixture) === nothing\ncheck_no_stale_explicit_imports.((Fixture,))\n")))
    @test code == 1
    @test any(l -> occursin("[D4] test/quality/explicit_imports.jl does not call `test_explicit_imports`", l), lines)
    @test any(l -> occursin("[D4] test/quality/explicit_imports.jl calls `check_no_implicit_imports` directly", l), lines)
    @test any(l -> occursin("[D4] test/quality/explicit_imports.jl calls `check_no_stale_explicit_imports` directly", l), lines)

    # disabling public checks with `= false` (deduplicated across calls)
    for kw in ("all_explicit_imports_are_public", "all_qualified_accesses_are_public")
        code, lines = check(fixture(Changes("test/quality/explicit_imports.jl" =>
            "using ExplicitImports, Fixture, Test\ntest_explicit_imports(Fixture; $kw = false)\ntest_explicit_imports(Fixture; $kw = false)\n")))
        @test code == 1
        @test count(l -> occursin("[D4] test/quality/explicit_imports.jl disables `$kw = false`", l), lines) == 1
    end
end

"Run `test-layout.jl` with `args`; return (exit code, stdout lines)."
function run_cli(args...)
    out = IOBuffer()
    code = run(pipeline(
        ignorestatus(`$(Base.julia_cmd()) --startup-file=no $SCRIPT $args`);
        stdout = out, stderr = devnull)).exitcode
    return code, filter(!isempty, split(String(take!(out)), '\n'))
end

"Run `test-layout.jl --check-order` on a directory; return (exit code, stdout lines)."
check_order(dir) = run_cli("--check-order", dir)

"Replace each `from => to` in `text`, throwing if any `from` does not occur."
function must_replace(text, pairs...)
    for p in pairs
        occursin(first(p), text) || error("not in text: $(repr(first(p)))")
    end
    return replace(text, pairs...)
end

const SORTED_RUNTESTS = """
using SafeTestsets

const GROUPS = isempty(ARGS) ? ["core", "slow"] : ARGS

if "core" in GROUPS
    @safetestset "Options" include("base/options.jl")
    @safetestset "Whole package" include("integration/solve.jl")
    @safetestset "Aqua" include("quality/aqua.jl")
    @safetestset "ExplicitImports" include("quality/explicit_imports.jl")
end
if "doctests" in GROUPS
    @safetestset "Doctests" include("quality/doctests.jl")
end
if "broken" in GROUPS
    @safetestset "Old API" include("base/old_api.jl")   # issue #12
end
"""

const SORTED_PARALLEL = must_replace(PARALLEL,
    "        \"Aqua\" => \"quality/aqua.jl\",\n" *
    "        \"ExplicitImports\" => \"quality/explicit_imports.jl\",\n" *
    "        \"Options\" => \"base/options.jl\",\n" *
    "        \"Whole package\" => \"integration/solve.jl\"," =>
    "        \"Options\" => \"base/options.jl\",\n" *
    "        \"Whole package\" => \"integration/solve.jl\",\n" *
    "        \"Aqua\" => \"quality/aqua.jl\",\n" *
    "        \"ExplicitImports\" => \"quality/explicit_imports.jl\",")

@testset "order: plain --check stays non-blocking on unsorted fixtures" begin
    # base RUNTESTS and PARALLEL both have an unsorted `core` group
    for dir in (fixture(), fixture(prt()))
        code, lines = check(dir)
        @test code == 0
        @test isempty(lines)
        vs = L.violations(dir)
        @test vs isa Vector{String}
        @test isempty(vs)
        @test L.layout(dir) isa NamedTuple
        @test L.ci_groups(dir) isa Tuple{Union{Nothing, Vector{String}}, Vector{String}}
        @test L.ci_options(dir) isa Tuple{Bool, Vector{String}}
    end
    @test L.tests_table(Meta.parseall(PARALLEL)) isa
          Vector{Pair{String, Vector{Pair{Any, String}}}}
end

@testset "order: sorted groups pass --check-order (serial and parallel)" begin
    for text in (SORTED_RUNTESTS, SORTED_PARALLEL)
        dir = fixture(Changes("test/runtests.jl" => text))
        code, lines = check_order(dir)
        @test code == 0
        @test isempty(lines)
        code2, lines2 = run_cli("--check", "--check-order", dir)
        @test code2 == 0
        @test isempty(lines2)
    end
end

@testset "order: unsorted groups fail --check-order (serial and parallel)" begin
    for (_, change) in (("serial", Changes()), ("parallel", prt()))
        dir = fixture(change)
        expected = "$(basename(dir)): [order] group \"core\": base/options.jl is out of order after quality/explicit_imports.jl"
        code, lines = check_order(dir)
        @test code == 1
        @test lines == [expected]
        # trailing slash keeps repository name
        code_slash, lines_slash = check_order(dir * "/")
        @test code_slash == 1
        @test lines_slash == [expected]
    end
    # multiple inversions in one group report each out-of-order pair
    rev = must_replace(SORTED_RUNTESTS,
        "    @safetestset \"Options\" include(\"base/options.jl\")\n" *
        "    @safetestset \"Whole package\" include(\"integration/solve.jl\")\n" *
        "    @safetestset \"Aqua\" include(\"quality/aqua.jl\")" =>
        "    @safetestset \"Aqua\" include(\"quality/aqua.jl\")\n" *
        "    @safetestset \"Whole package\" include(\"integration/solve.jl\")\n" *
        "    @safetestset \"Options\" include(\"base/options.jl\")")
    # quality/aqua.jl > integration/solve.jl > base/options.jl -> two inversions
    vs = L.order_violations(fixture(Changes("test/runtests.jl" => rev)))
    @test length(vs) == 2
    @test endswith(vs[1],
        ": [order] group \"core\": integration/solve.jl is out of order after quality/aqua.jl")
    @test endswith(vs[2],
        ": [order] group \"core\": base/options.jl is out of order after integration/solve.jl")
end

@testset "order: multi-group files check each group independently" begin
    # `core` ends with quality/* while `slow` starts with base/* — sorted independently
    multi_serial_ok = """
using SafeTestsets

const GROUPS = isempty(ARGS) ? ["core", "slow"] : ARGS

if "core" in GROUPS
    @safetestset "Aqua" include("quality/aqua.jl")
    @safetestset "ExplicitImports" include("quality/explicit_imports.jl")
end
if "slow" in GROUPS
    @safetestset "Options" include("base/options.jl")
    @safetestset "Whole package" include("integration/solve.jl")
end
if "doctests" in GROUPS
    @safetestset "Doctests" include("quality/doctests.jl")
end
if "broken" in GROUPS
    @safetestset "Old API" include("base/old_api.jl")   # issue #12
end
"""
    multi_parallel_ok = must_replace(PARALLEL,
        "    \"core\" => [\n" *
        "        \"Aqua\" => \"quality/aqua.jl\",\n" *
        "        \"ExplicitImports\" => \"quality/explicit_imports.jl\",\n" *
        "        \"Options\" => \"base/options.jl\",\n" *
        "        \"Whole package\" => \"integration/solve.jl\",\n" *
        "    ]," =>
        "    \"core\" => [\n" *
        "        \"Aqua\" => \"quality/aqua.jl\",\n" *
        "        \"ExplicitImports\" => \"quality/explicit_imports.jl\",\n" *
        "    ],\n" *
        "    \"slow\" => [\n" *
        "        \"Options\" => \"base/options.jl\",\n" *
        "        \"Whole package\" => \"integration/solve.jl\",\n" *
        "    ],")
    for text in (multi_serial_ok, multi_parallel_ok)
        dir = fixture(Changes("test/runtests.jl" => text))
        code, lines = check_order(dir)
        @test code == 0
        @test isempty(lines)
    end

    # `core` sorted, `slow` unsorted -> reports `slow` only
    multi_serial_bad = must_replace(multi_serial_ok,
        "    @safetestset \"Options\" include(\"base/options.jl\")\n" *
        "    @safetestset \"Whole package\" include(\"integration/solve.jl\")" =>
        "    @safetestset \"Whole package\" include(\"integration/solve.jl\")\n" *
        "    @safetestset \"Options\" include(\"base/options.jl\")")
    multi_parallel_bad = must_replace(multi_parallel_ok,
        "        \"Options\" => \"base/options.jl\",\n" *
        "        \"Whole package\" => \"integration/solve.jl\"," =>
        "        \"Whole package\" => \"integration/solve.jl\",\n" *
        "        \"Options\" => \"base/options.jl\",")
    for text in (multi_serial_bad, multi_parallel_bad)
        dir = fixture(Changes("test/runtests.jl" => text))
        code, lines = check_order(dir)
        @test code == 1
        @test lines == [
            "$(basename(dir)): [order] group \"slow\": base/options.jl is out of order after integration/solve.jl",
        ]
    end

    # both `core` and `slow` unsorted -> reports both groups
    both_bad = must_replace(multi_serial_bad,
        "    @safetestset \"Aqua\" include(\"quality/aqua.jl\")\n" *
        "    @safetestset \"ExplicitImports\" include(\"quality/explicit_imports.jl\")" =>
        "    @safetestset \"ExplicitImports\" include(\"quality/explicit_imports.jl\")\n" *
        "    @safetestset \"Aqua\" include(\"quality/aqua.jl\")")
    vs = L.order_violations(fixture(Changes("test/runtests.jl" => both_bad)))
    @test length(vs) == 2
    @test any(l -> occursin("[order] group \"core\": quality/aqua.jl", l), vs)
    @test any(l -> occursin("[order] group \"slow\": base/options.jl", l), vs)
end

@testset "order: edges — 0/1 entries, duplicates, UTF-8 order, normalisation, malformed" begin
    # 0-entry serial group and 1-entry groups are always sorted
    with_empty = must_replace(SORTED_RUNTESTS,
        "if \"doctests\" in GROUPS" => "if \"slow\" in GROUPS\nend\nif \"doctests\" in GROUPS")
    @test isempty(L.order_violations(fixture(Changes("test/runtests.jl" => with_empty))))

    # duplicate paths in the same group do not crash or trigger a false [order] when sorted
    dup_serial = must_replace(SORTED_RUNTESTS,
        "    @safetestset \"Options\" include(\"base/options.jl\")\n" =>
        "    @safetestset \"Options\" include(\"base/options.jl\")\n    @safetestset \"Options 2\" include(\"base/options.jl\")\n")
    dup_parallel = must_replace(SORTED_PARALLEL,
        "        \"Options\" => \"base/options.jl\",\n" =>
        "        \"Options\" => \"base/options.jl\",\n        \"Options 2\" => \"base/options.jl\",\n")
    for text in (dup_serial, dup_parallel)
        dir = fixture(Changes("test/runtests.jl" => text))
        code, lines = check_order(dir)
        @test code == 0
        @test isempty(lines)
        # combined --check --check-order reports D8 duplicate and no [order]
        code2, lines2 = run_cli("--check", "--check-order", dir)
        @test code2 == 1
        @test any(l -> occursin("[D8] base/options.jl is listed more than once", l), lines2)
        @test !any(l -> occursin("[order]", l), lines2)
    end
    # duplicate paths after an out-of-order entry still report [order] without crashing
    dup_unsorted = must_replace(RUNTESTS,
        "    @safetestset \"Options\" include(\"base/options.jl\")\n" =>
        "    @safetestset \"Options\" include(\"base/options.jl\")\n    @safetestset \"Options 2\" include(\"base/options.jl\")\n")
    vs_dup = L.order_violations(fixture(Changes("test/runtests.jl" => dup_unsorted)))
    @test length(vs_dup) == 1
    @test occursin("[order] group \"core\": base/options.jl is out of order after quality/explicit_imports.jl",
        only(vs_dup))

    # standard UTF-8 code point order (`<=`): uppercase precedes lowercase ('Z' < 'o')
    upper_ok = must_replace(SORTED_RUNTESTS,
        "    @safetestset \"Options\" include(\"base/options.jl\")\n" =>
        "    @safetestset \"Zebra\" include(\"base/Zebra.jl\")\n    @safetestset \"Options\" include(\"base/options.jl\")\n")
    upper_bad = must_replace(SORTED_RUNTESTS,
        "    @safetestset \"Options\" include(\"base/options.jl\")\n" =>
        "    @safetestset \"Options\" include(\"base/options.jl\")\n    @safetestset \"Zebra\" include(\"base/Zebra.jl\")\n")
    extra_zebra = Changes("test/base/Zebra.jl" => "using Test, Fixture\n@test Fixture.f() == 1\n")
    @test isempty(L.order_violations(fixture(merge(extra_zebra, Changes("test/runtests.jl" => upper_ok)))))
    vs_case = L.order_violations(fixture(merge(extra_zebra, Changes("test/runtests.jl" => upper_bad))))
    @test length(vs_case) == 1
    @test occursin("[order] group \"core\": base/Zebra.jl is out of order after base/options.jl",
        only(vs_case))

    # path normalisation: leading ./ normalises to forward-slash relative path; backslash converts to /
    dot_path = must_replace(SORTED_RUNTESTS,
        "include(\"base/options.jl\")" => "include(\"./base/options.jl\")")
    @test isempty(L.order_violations(fixture(Changes("test/runtests.jl" => dot_path))))
    @test L.normrel("a\\b\\c.jl") == "a/b/c.jl"

    # bare include outside any group (`group === nothing`) is skipped without crashing
    ungrouped = must_replace(SORTED_RUNTESTS,
        "if \"core\" in GROUPS\n" => "include(\"quality/aqua.jl\")\nif \"core\" in GROUPS\n")
    @test isempty(L.order_violations(fixture(Changes("test/runtests.jl" => ungrouped))))

    # missing or unparseable runtests.jl returns empty without crashing
    @test isempty(L.order_violations(fixture(Changes("test/runtests.jl" => nothing))))
    @test isempty(L.order_violations(fixture(Changes("test/runtests.jl" => "if \"core\" in GROUPS\n"))))
end

@testset "order: CLI flags and multi-repository runs" begin
    sorted_dir = fixture(Changes("test/runtests.jl" => SORTED_RUNTESTS))
    unsorted_dir = fixture()
    both_dir = fixture(Changes("test/Project.toml" => nothing))

    # combined --check and --check-order in either flag order reports both layout and [order]
    for flags in (("--check", "--check-order"), ("--check-order", "--check"))
        code, lines = run_cli(flags..., both_dir)
        @test code == 1
        @test any(l -> occursin("[D1] test/Project.toml does not exist", l), lines)
        @test any(l -> occursin("[order] group \"core\": base/options.jl", l), lines)
    end

    # multi-repository --check-order checks every repo and exits 1 if any is unsorted
    code, lines = run_cli("--check-order", sorted_dir, unsorted_dir)
    @test code == 1
    @test length(lines) == 1
    @test startswith(only(lines), "$(basename(unsorted_dir)): [order]")
    code_ok, lines_ok = run_cli("--check-order", sorted_dir, sorted_dir)
    @test code_ok == 0
    @test isempty(lines_ok)

    # invalid CLI arguments exit 2
    for bad_args in ((), ("--check",), ("--check-order",), (sorted_dir,),
        ("--bogus", sorted_dir), ("--check", "--bogus", sorted_dir))
        code, _ = run_cli(bad_args...)
        @test code == 2
    end

    # parse_cli unit tests
    @test L.parse_cli(["--check", "r"]) == (check = true, check_order = false, repos = ["r"])
    @test L.parse_cli(["--check-order", "r"]) == (check = false, check_order = true, repos = ["r"])
    @test L.parse_cli(["--check", "--check-order", "r1", "r2"]) ==
          (check = true, check_order = true, repos = ["r1", "r2"])
    @test L.parse_cli(["--check-order", "--check", "r"]) ==
          (check = true, check_order = true, repos = ["r"])
    @test L.parse_cli(["--check", "r", "--check-order"]) ==
          (check = true, check_order = true, repos = ["r"])
    @test L.parse_cli(["--check", "--", "-weird"]) ==
          (check = true, check_order = false, repos = ["-weird"])
    @test_throws r"^ArgumentError: unknown option: --bogus$" L.parse_cli(["--bogus", "r"])
    @test_throws r"^ArgumentError: unknown option: --bogus$" L.parse_cli(["--check", "--bogus", "r"])
    @test_throws r"^ArgumentError: expected --check and/or --check-order" L.parse_cli(String[])
    @test_throws r"^ArgumentError: expected --check and/or --check-order" L.parse_cli(["r"])
    @test_throws r"^ArgumentError: expected --check and/or --check-order" L.parse_cli(["--check"])
    @test_throws r"^ArgumentError: expected --check and/or --check-order" L.parse_cli(["--check-order"])
end
