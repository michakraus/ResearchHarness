#!/usr/bin/env julia
#
# Checks for check.jl. Companion to it; run after any change to it.
#
#   julia --startup-file=no check-test.jl
#
# Exits non-zero if any case fails. Each case builds a repository in a temporary directory: a base
# commit on main, and a topic branch with the change under test. `check.jl range main topic` then
# runs in it, and `check.jl staged` for the cases of the staged diff. Git reads no configuration of
# the user: HOME is the temporary directory and the system file is off.

using Test

const SCRIPT = joinpath(@__DIR__, "check.jl")

const PROJECT = """
    name = "Fixture"
    uuid = "8c1f4f2e-3a4b-4c5d-9e6f-0a1b2c3d4e5f"
    version = "0.1.0"

    [deps]
    LinearAlgebra = "37e2e46d-f89d-539d-b4ee-838fcccc9c8e"

    [compat]
    julia = "1.12"
    """

const CHANGELOG = """
    # Changelog

    The changes of each release.

    ## [Unreleased] — targeting 0.2.0

    ## [0.1.0] — 2026-11-17

    * The first release.
    """

const BASE = Dict(
    "Project.toml" => PROJECT,
    "CHANGELOG.md" => CHANGELOG,
    "README.md" => "# Fixture\n\nThe README previously said this.\n",
    "src/Fixture.jl" => "module Fixture\n\n# A comment.\nf(x) = x\n\nend\n",
    "docs/src/index.md" => "# Fixture\n",
    ".JuliaFormatter.toml" => "style = \"sciml\"\n",
)

const FRAGMENT_BASE = Dict("changelog.d/README.md" => "The fragments.\n")

"The harness Julia environment, which holds JuliaFormatter for the stage `format`."
const HARNESS_JULIA = get(ENV, "RESEARCH_HARNESS_JULIA",
    joinpath(homedir(), ".local", "share", "research-harness", "julia"))

"""
The environment of git in a fixture: no global or system configuration, a fixed identity. The
depot and the harness Julia environment of this process stay, so check.jl loads JuliaFormatter
with HOME moved.
"""
environment(home) = [
    "HOME" => home, "GIT_CONFIG_NOSYSTEM" => "1", "GIT_CONFIG_GLOBAL" => joinpath(home, "none"),
    "GIT_AUTHOR_NAME" => "Fixture", "GIT_AUTHOR_EMAIL" => "fixture@example.invalid",
    "GIT_COMMITTER_NAME" => "Fixture", "GIT_COMMITTER_EMAIL" => "fixture@example.invalid",
    "PATH" => ENV["PATH"], "JULIA_DEPOT_PATH" => join(DEPOT_PATH, ":"),
    "RESEARCH_HARNESS_JULIA" => HARNESS_JULIA,
]

"Write each `path => text` of `files` below `dir`; a `nothing` text deletes the file."
function write_files(dir, files)
    for (path, text) in files
        file = joinpath(dir, path)
        if text === nothing
            rm(file; force = true)
        else
            mkpath(dirname(file))
            write(file, text)
        end
    end
end

"""
A repository with `BASE`, changed by `base` on main, and a branch `topic` with the commits of
`commits`: each a `files => message` pair. With `stage`, the files of `stage` are written and
staged on top of the topic branch. Returns the repository and its environment.
"""
function fixture(commits; base = Dict{String, Any}(), stage = nothing)
    dir = mktempdir()
    repo = joinpath(dir, "repo")
    mkpath(repo)
    env = environment(dir)
    git(args) = run(pipeline(setenv(`git -C $repo $args`, env); stdout = devnull))
    git(`init -q -b main`)
    write_files(repo, merge(BASE, base))
    git(`add -A`)
    git(`commit -q -m base`)
    git(`switch -q -c topic`)
    for (files, message) in commits
        write_files(repo, files)
        git(`add -A`)
        git(`commit -q --allow-empty -m $message`)
    end
    if stage !== nothing
        write_files(repo, stage)
        git(`add -A`)
    end
    return repo, env
end

"""
Run check.jl with `args` in `repo`; return (exit code, stdout and stderr with their colours
removed). A run that throws fails the enclosing testset, so a case that expects exit 1 cannot pass
on a crash.
"""
function check(repo, env, args...)
    out = IOBuffer()
    cmd = setenv(`$(Base.julia_cmd()) --startup-file=no $SCRIPT $args`, env; dir = repo)
    code = run(pipeline(ignorestatus(cmd); stdout = out, stderr = out)).exitcode
    text = replace(String(take!(out)), r"\e\[[0-9;]*m" => "")
    @test !occursin("Stacktrace:", text)
    return code, text
end

"Run the range stages on the topic branch of a fixture with `commits`."
range_check(commits; kwargs...) = check(fixture(commits; kwargs...)..., "range", "main", "topic")

"An Unreleased entry: CHANGELOG with `line` below the Unreleased heading."
unreleased(line) = replace(CHANGELOG, "targeting 0.2.0\n" => "targeting 0.2.0\n\n$line\n")

const CODE = "src/Fixture.jl" => "module Fixture\n\n# A comment.\nf(x) = 2x\n\nend\n"

@testset "check.jl" verbose = true begin
    @testset "changelog" begin
        @testset "a change of src/ with an Unreleased entry passes" begin
            code, out = range_check([Dict(CODE, "CHANGELOG.md" => unreleased("* `f` doubles.")) => "f"])
            @test code == 0
            @test occursin("changelog: ok", out)
        end
        @testset "a change of src/ without an entry fails, naming the path" begin
            code, out = range_check([Dict(CODE) => "f"])
            @test code == 1
            @test occursin("changelog: FAILED — `src/Fixture.jl` changes", out)
        end
        @testset "a change of ext/ without an entry fails" begin
            code, out = range_check([Dict("ext/E.jl" => "module E end\n") => "e"])
            @test code == 1
            @test occursin("`ext/E.jl`", out)
        end
        @testset "a change of the docs and the tests alone needs no entry" begin
            code, out = range_check([Dict("docs/src/index.md" => "# Fixture\n\nMore.\n",
                "test/runtests.jl" => "using Test\n") => "docs"])
            @test code == 0
            @test occursin("changelog: no change below src/ or ext/", out)
        end
        @testset "a bump of [compat] alone needs no entry" begin
            bumped = replace(PROJECT, "julia = \"1.12\"" => "julia = \"1.12\"\nLinearAlgebra = \"1\"")
            code, out = range_check([Dict("Project.toml" => bumped) => "compat"])
            @test code == 0
            @test occursin("changelog: no change", out)
        end
        @testset "a new dependency in Project.toml needs an entry" begin
            added = replace(PROJECT, "[deps]\n" => "[deps]\nRandom = \"9a3f8284-a2c9-5f02-9a11-845980a1fd5c\"\n")
            code, out = range_check([Dict("Project.toml" => added) => "deps"])
            @test code == 1
            @test occursin("`Project.toml` changes", out)
        end
        @testset "a Project.toml that does not parse needs an entry" begin
            code, out = range_check([Dict("Project.toml" => "name = \n") => "broken"])
            @test code == 1
        end
        @testset "a fragment of changelog.d/ records the change" begin
            for suffix in (".breaking.md", ".feature.md", ".fix.md", ".changed.md")
                code, _ = range_check(
                    [Dict(CODE, "changelog.d/doubles$suffix" => "* `f` doubles.\n") => "f"];
                    base = FRAGMENT_BASE,
                )
                @test code == 0
            end
        end
        @testset "an edit of changelog.d/README.md records nothing" begin
            code, _ = range_check(
                [Dict(CODE, "changelog.d/README.md" => "The fragments, each a file.\n") => "f"];
                base = FRAGMENT_BASE,
            )
            @test code == 1
        end
        @testset "a fragment in a subdirectory of changelog.d/ records nothing" begin
            code, _ = range_check(
                [Dict(CODE, "changelog.d/old/doubles.fix.md" => "* `f`.\n") => "f"];
                base = FRAGMENT_BASE,
            )
            @test code == 1
        end
        @testset "direct CHANGELOG.md edit fails in a changelog.d/ repository" begin
            # Feature PR editing CHANGELOG.md directly is refused.
            code, out = range_check(
                [Dict(CODE, "CHANGELOG.md" => unreleased("* `f` doubles.")) => "f"];
                base = FRAGMENT_BASE,
            )
            @test code == 1
            @test occursin("direct CHANGELOG.md edit", out)

            # Docs-only PR editing CHANGELOG.md directly is also refused.
            code, out = range_check(
                [Dict("docs/src/index.md" => "# Fixture\n\nMore.\n", "CHANGELOG.md" => unreleased("* Docs.")) => "docs"];
                base = FRAGMENT_BASE,
            )
            @test code == 1
            @test occursin("direct CHANGELOG.md edit", out)

            # Adding a valid fragment does not excuse a direct CHANGELOG.md edit.
            code, out = range_check(
                [Dict(CODE, "CHANGELOG.md" => unreleased("* `f` doubles."), "changelog.d/f.fix.md" => "* Fix.\n") => "f"];
                base = FRAGMENT_BASE,
            )
            @test code == 1
            @test occursin("direct CHANGELOG.md edit", out)

            # Deleting an old fragment alongside a src/ change is not a rollup commit.
            code, out = range_check(
                [Dict(CODE, "CHANGELOG.md" => unreleased("* `f` doubles."), "changelog.d/old.fix.md" => nothing) => "f"];
                base = merge(FRAGMENT_BASE, Dict("changelog.d/old.fix.md" => "* Old.\n")),
            )
            @test code == 1
            @test occursin("direct CHANGELOG.md edit", out)

            # Deleting an old fragment alongside an ext/ change is not a rollup commit.
            code, out = range_check(
                [Dict("ext/E.jl" => "module E end\n", "CHANGELOG.md" => unreleased("* Ext."), "changelog.d/old.fix.md" => nothing) => "ext"];
                base = merge(FRAGMENT_BASE, Dict("changelog.d/old.fix.md" => "* Old.\n")),
            )
            @test code == 1
            @test occursin("direct CHANGELOG.md edit", out)

            # Deleting changelog.d/README.md is not deleting a fragment (not a rollup commit).
            code, out = range_check(
                [Dict("CHANGELOG.md" => unreleased("* Direct."), "changelog.d/README.md" => nothing) => "rm-readme"];
                base = FRAGMENT_BASE,
            )
            @test code == 1
            @test occursin("direct CHANGELOG.md edit", out)

            # Missing entry hint in a changelog.d/ repo points to changelog.d/, not CHANGELOG.md.
            code, out = range_check([Dict(CODE) => "f"]; base = FRAGMENT_BASE)
            @test code == 1
            @test occursin("changelog.d/", out)
            @test !occursin("Add a line under", out)
        end
        @testset "a PR introducing changelog.d/ for the first time may edit CHANGELOG.md" begin
            code, out = range_check(
                [Dict(CODE, "changelog.d/README.md" => "The fragments.\n", "CHANGELOG.md" => unreleased("* Init.")) => "init"],
            )
            @test code == 0
            @test occursin("changelog: ok", out)
        end
        @testset "a regular file named changelog.d is not a changelog.d/ directory" begin
            code, out = range_check(
                [Dict(CODE, "CHANGELOG.md" => unreleased("* Direct.")) => "f"];
                base = Dict("changelog.d" => "not a dir\n"),
            )
            @test code == 0
            @test occursin("changelog: ok", out)
        end
        @testset "rollup commit passes in a changelog.d/ repository" begin
            code, out = range_check(
                [Dict("CHANGELOG.md" => unreleased("* Old."), "changelog.d/old.fix.md" => nothing) => "rollup"];
                base = merge(FRAGMENT_BASE, Dict("changelog.d/old.fix.md" => "* Old.\n")),
            )
            @test code == 0
            @test occursin("changelog:", out)
        end
        @testset "release commit passes in a changelog.d/ repository" begin
            bumped = replace(PROJECT, "version = \"0.1.0\"" => "version = \"0.2.0\"")
            released = replace(CHANGELOG, "## [Unreleased] — targeting 0.2.0\n" =>
                "## [Unreleased]\n\n## [0.2.0] — 2026-12-25\n\n### Bug Fixes\n\n* Old.\n")
            code, out = range_check(
                [Dict("Project.toml" => bumped, "CHANGELOG.md" => released, "changelog.d/old.fix.md" => nothing) => "release"];
                base = merge(FRAGMENT_BASE, Dict("changelog.d/old.fix.md" => "* Old.\n")),
            )
            @test code == 0
            @test occursin("changelog: ok", out)

            # Release commit also touching src/ passes via is_release (not is_rollup).
            code, out = range_check(
                [Dict(CODE, "Project.toml" => bumped, "CHANGELOG.md" => released, "changelog.d/old.fix.md" => nothing) => "release-src"];
                base = merge(FRAGMENT_BASE, Dict("changelog.d/old.fix.md" => "* Old.\n")),
            )
            @test code == 0
            @test occursin("changelog: ok", out)

            # Version bump with direct CHANGELOG.md edit and no deleted fragment fails.
            code, out = range_check(
                [Dict("Project.toml" => bumped, "CHANGELOG.md" => released, "changelog.d/f.fix.md" => "* New.\n") => "bump-no-del"];
                base = FRAGMENT_BASE,
            )
            @test code == 1
            @test occursin("direct CHANGELOG.md edit", out)

            # A version downgrade is not a release commit.
            downgraded = replace(PROJECT, "version = \"0.1.0\"" => "version = \"0.0.9\"")
            code, out = range_check(
                [Dict(CODE, "Project.toml" => downgraded, "CHANGELOG.md" => released, "changelog.d/old.fix.md" => nothing) => "downgrade"];
                base = merge(FRAGMENT_BASE, Dict("changelog.d/old.fix.md" => "* Old.\n")),
            )
            @test code == 1
            @test occursin("direct CHANGELOG.md edit", out)
        end
        @testset "package repositories reject invalid fragment suffixes" begin
            for bad in ("changelog.d/topic.md", "changelog.d/topic.typo.md", "changelog.d/.fix.md", "changelog.d/ .fix.md")
                code, out = range_check(
                    [Dict(CODE, bad => "* Entry.\n") => "f"];
                    base = FRAGMENT_BASE,
                )
                @test code == 1
                @test occursin(bad, out)
            end
            # Even without code changes, an added invalid fragment fails in a package repo.
            code, out = range_check(
                [Dict("changelog.d/topic.md" => "* Docs.\n") => "docs"];
                base = FRAGMENT_BASE,
            )
            @test code == 1
            @test occursin("changelog.d/topic.md", out)

            # Adding or removing Project.toml in a changelog.d/ repo still enforces package suffixes.
            code, out = range_check(
                [Dict(CODE, "Project.toml" => PROJECT, "changelog.d/topic.md" => "* New pkg.\n") => "add-pkg"];
                base = merge(FRAGMENT_BASE, Dict("Project.toml" => nothing)),
            )
            @test code == 1
            @test occursin("changelog.d/topic.md", out)

            code, out = range_check(
                [Dict(CODE, "Project.toml" => nothing, "changelog.d/topic.md" => "* Drop pkg.\n") => "drop-pkg"];
                base = FRAGMENT_BASE,
            )
            @test code == 1
            @test occursin("changelog.d/topic.md", out)

            # Corrupt or non-UTF-8 Project.toml fails closed as a package repo and rejects topic.md.
            for (label, bad_proj) in (("corrupt", "name = [\n"), ("non-utf8", String(UInt8[0x5b, 0x64, 0x65, 0x70, 0x73, 0x5d, 0x0a, 0x23, 0x20, 0xff, 0x0a])))
                code, out = range_check(
                    [Dict(CODE, "changelog.d/topic.md" => "* $label.\n") => label];
                    base = merge(FRAGMENT_BASE, Dict("Project.toml" => bad_proj)),
                )
                @test code == 1
                @test occursin("invalid fragment filename", out)
            end
        end
        @testset "flat repositories accept fragments without a section suffix" begin
            flat_base = merge(FRAGMENT_BASE, Dict("Project.toml" => nothing))
            code, _ = range_check(
                [Dict(CODE, "changelog.d/topic.md" => "* Flat entry.\n") => "f"];
                base = flat_base,
            )
            @test code == 0

            # Direct CHANGELOG.md edits are still refused in flat changelog.d/ repos.
            code, out = range_check(
                [Dict(CODE, "CHANGELOG.md" => unreleased("* Direct.")) => "f"];
                base = flat_base,
            )
            @test code == 1
            @test occursin("direct CHANGELOG.md edit", out)

            # Missing entry hint in a flat changelog.d/ repo also points to changelog.d/.
            code, out = range_check([Dict(CODE) => "f"]; base = flat_base)
            @test code == 1
            @test occursin("changelog.d/", out)
            @test !occursin("Add a line under", out)

            # A Project.toml without `name` or with whitespace-only `name` is also a flat repository.
            env_project = "[deps]\nLinearAlgebra = \"37e2e46d-f89d-539d-b4ee-838fcccc9c8e\"\n"
            code, _ = range_check(
                [Dict(CODE, "changelog.d/topic.md" => "* Env entry.\n") => "f"];
                base = merge(FRAGMENT_BASE, Dict("Project.toml" => env_project)),
            )
            @test code == 0

            blank_name = replace(PROJECT, "\"Fixture\"" => "\"   \"")
            code, _ = range_check(
                [Dict(CODE, "changelog.d/topic.md" => "* Blank name.\n") => "f"];
                base = merge(FRAGMENT_BASE, Dict("Project.toml" => blank_name)),
            )
            @test code == 0
        end
        @testset "Changelog: none passes in a changelog.d/ repository" begin
            code, _ = range_check(
                [Dict(CODE) => "Refactor f\n\nChangelog: none"];
                base = FRAGMENT_BASE,
            )
            @test code == 0
        end
        @testset "an edit of a released section records nothing" begin
            edited = replace(CHANGELOG, "* The first release.\n" => "* The first release.\n* `f` doubles.\n")
            code, _ = range_check([Dict(CODE, "CHANGELOG.md" => edited) => "f"])
            @test code == 1
        end
        @testset "a line of the preamble records nothing" begin
            edited = replace(CHANGELOG, "The changes of each release.\n" => "The changes of each release, by version.\n")
            code, _ = range_check([Dict(CODE, "CHANGELOG.md" => edited) => "f"])
            @test code == 1
        end
        @testset "a blank line under Unreleased records nothing" begin
            code, _ = range_check([Dict(CODE, "CHANGELOG.md" => unreleased("")) => "f"])
            @test code == 1
        end
        @testset "a release heading that the range adds records the change" begin
            released = replace(CHANGELOG, "## [Unreleased] — targeting 0.2.0\n" =>
                "## [Unreleased]\n\n## [0.2.0] — 2026-12-06\n\n* `f` doubles.\n")
            code, _ = range_check([Dict(CODE, "CHANGELOG.md" => released) => "release"])
            @test code == 0
        end
        @testset "the trailer `Changelog: none` records the change" begin
            code, _ = range_check([Dict(CODE) => "Refactor f\n\nChangelog: none"])
            @test code == 0
        end
        @testset "the trailer on any commit of the range counts" begin
            code, _ = range_check([Dict(CODE) => "f", Dict() => "Note\n\nChangelog: None"])
            @test code == 0
        end
        @testset "the word none in a body that is no trailer records nothing" begin
            code, _ = range_check([Dict(CODE) => "Refactor f\n\nChangelog: none needed, I think.\nMore text."])
            @test code == 1
        end
        @testset "a Changelog trailer with extra words records nothing" begin
            code, _ = range_check([Dict(CODE) => "Refactor f\n\nChangelog: none needed"])
            @test code == 1
        end
        @testset "log.showSignature=true does not spoof a Changelog: none trailer" begin
            repo, env = fixture([]; base = FRAGMENT_BASE)
            dir = dirname(repo)
            fake_gpg = joinpath(dir, "fakegpg")
            write(fake_gpg, "#!/bin/sh\necho none >&2\nexit 0\n")
            chmod(fake_gpg, 0o755)
            write_files(repo, Dict(CODE))
            run(pipeline(setenv(`git -C $repo add -A`, env); stdout = devnull))
            tree_sha = strip(read(setenv(`git -C $repo write-tree`, env), String))
            parent_sha = strip(read(setenv(`git -C $repo rev-parse HEAD`, env), String))
            raw_file = joinpath(dir, "signed-commit")
            write(
                raw_file,
                "tree $tree_sha\nparent $parent_sha\n" *
                "author Fixture <fixture@example.invalid> 1700000000 +0000\n" *
                "committer Fixture <fixture@example.invalid> 1700000000 +0000\n" *
                "gpgsig -----BEGIN PGP SIGNATURE-----\n \n fake\n -----END PGP SIGNATURE-----\n\n" *
                "Signed commit without changelog trailer\n",
            )
            signed_sha = strip(
                read(
                    pipeline(
                        setenv(`git -C $repo hash-object -t commit -w --stdin`, env);
                        stdin = raw_file,
                    ),
                    String,
                ),
            )
            run(pipeline(setenv(`git -C $repo reset -q --hard $signed_sha`, env); stdout = devnull))
            run(pipeline(setenv(`git -C $repo config log.showSignature true`, env); stdout = devnull))
            run(pipeline(setenv(`git -C $repo config gpg.openpgp.program $fake_gpg`, env); stdout = devnull))
            code, out = check(repo, env, "range", "main", "topic")
            @test code == 1
            @test occursin("changelog: FAILED", out)
        end
        @testset "an entry on main after the fork point is not the topic's" begin
            code, _ = range_check([Dict(CODE) => "f"];
                base = Dict("CHANGELOG.md" => unreleased("* Something of main.")))
            @test code == 1
        end
        @testset "a range that git cannot read fails" begin
            repo, env = fixture([Dict(CODE) => "f"])
            code, out = check(repo, env, "range", "main", "nosuchbranch")
            @test code == 1
            @test occursin("changelog: FAILED — git cannot list", out)
        end
    end

    @testset "tense" begin
        entry = "CHANGELOG.md" => unreleased("* Docs.")
        @testset "an added docstring line with `previously` fails, naming file and line" begin
            src = "module Fixture\n\n\"\"\"\n    f(x)\n\nTwice `x`; previously the identity.\n\"\"\"\nf(x) = 2x\n\nend\n"
            code, out = range_check([Dict("src/Fixture.jl" => src, entry) => "f"])
            @test code == 1
            @test occursin("tense: FAILED", out)
            @test occursin("src/Fixture.jl:6: previously:", out)
        end
        @testset "an added comment with `it used to be` fails" begin
            src = "module Fixture\n\n# It used to be slower.\nf(x) = x\n\nend\n"
            code, out = range_check([Dict("src/Fixture.jl" => src, entry) => "f"])
            @test code == 1
            @test occursin("src/Fixture.jl:3: used to:", out)
        end
        @testset "the participle `used to build` passes" begin
            src = "module Fixture\n\n# The tolerance used to stop the iteration.\nf(x) = x\n\nend\n"
            code, out = range_check([Dict("src/Fixture.jl" => src, entry) => "f"])
            @test code == 0
            @test occursin("tense: ok", out)
        end
        @testset "now, currently and no longer pass" begin
            src = "module Fixture\n\n# The iterate no longer moves; the stage currently active is now done.\nf(x) = x\n\nend\n"
            code, _ = range_check([Dict("src/Fixture.jl" => src, entry) => "f"])
            @test code == 0
        end
        @testset "a word in a string of code passes" begin
            src = "module Fixture\n\nf(x) = error(\"previously defined\")\n\nend\n"
            code, _ = range_check([Dict("src/Fixture.jl" => src, entry) => "f"])
            @test code == 0
        end
        @testset "a # inside a string opens no comment" begin
            src = "module Fixture\n\nf(x) = \"# previously\" * x\n\nend\n"
            code, _ = range_check([Dict("src/Fixture.jl" => src, entry) => "f"])
            @test code == 0
        end
        @testset "a fenced block of a docstring passes" begin
            src = "module Fixture\n\n\"\"\"\n```julia\n# previously\nf(1)\n```\n\"\"\"\nf(x) = x\n\nend\n"
            code, _ = range_check([Dict("src/Fixture.jl" => src, entry) => "f"])
            @test code == 0
        end
        @testset "a line with `tense: ignore` passes" begin
            src = "module Fixture\n\n# Previously Fixture.g. tense: ignore\nf(x) = x\n\nend\n"
            code, _ = range_check([Dict("src/Fixture.jl" => src, entry) => "f"])
            @test code == 0
        end
        @testset "an unchanged line with a hit passes; only added lines count" begin
            code, out = range_check([Dict("README.md" => "# Fixture\n\nThe README previously said this.\n\nMore.\n") => "readme"])
            @test code == 0
            @test occursin("tense: ok", out)
        end
        @testset "an added README line with `as of v0.3` fails" begin
            code, out = range_check([Dict("README.md" => "# Fixture\n\nAs of v0.3 the API is stable.\n") => "readme"])
            @test code == 1
            @test occursin("README.md:3: as of <version or date>:", out)
        end
        @testset "`as of` before a word that is no version passes" begin
            code, _ = range_check([Dict("README.md" => "# Fixture\n\nThe error as of exponent zero.\n") => "readme"])
            @test code == 0
        end
        @testset "`since 2026` in a docs page fails" begin
            code, out = range_check([Dict("docs/src/index.md" => "# Fixture\n\nStable since 2026-11.\n") => "docs"])
            @test code == 1
            @test occursin("docs/src/index.md:3: since <date>:", out)
        end
        @testset "a code span and a quotation in Markdown pass" begin
            md = "# Fixture\n\nThe words `previously` and \"from now on\" date a text.\n"
            code, _ = range_check([Dict("docs/src/index.md" => md) => "docs"])
            @test code == 0
        end
        @testset "a fenced block of Markdown passes" begin
            md = "# Fixture\n\n```\npreviously\n```\n"
            code, _ = range_check([Dict("docs/src/index.md" => md) => "docs"])
            @test code == 0
        end
        @testset "CHANGELOG.md and changelog.d/ hold the history and pass" begin
            code, _ = range_check([Dict(CODE, "CHANGELOG.md" => unreleased("* `f` previously returned `x`."),
                "changelog.d/f.fix.md" => "* Previously the identity.\n") => "f"])
            @test code == 0
        end
        @testset "a comment of test/ names its regression and passes" begin
            code, _ = range_check([Dict("test/f.jl" => "# It used to raise an error.\n@test f(1) == 2\n") => "t"])
            @test code == 0
        end
        @testset "a Markdown file outside the docs passes" begin
            code, _ = range_check([Dict("notes/plan.md" => "Previously planned.\n") => "notes"])
            @test code == 0
        end
        @testset "an instruction file in a subdirectory is read" begin
            code, out = range_check([Dict("test/CLAUDE.md" => "From now on, run the suite.\n") => "rules"])
            @test code == 1
            @test occursin("test/CLAUDE.md:1: from now on:", out)
        end
        @testset "a renamed file adds no line" begin
            code, _ = range_check([Dict("README.md" => nothing, "docs/src/readme.md" => BASE["README.md"]) => "move"])
            @test code == 0
        end
        @testset "both stages report, and either fails the range" begin
            src = "module Fixture\n\n# Previously the identity.\nf(x) = 2x\n\nend\n"
            code, out = range_check([Dict("src/Fixture.jl" => src) => "f"])
            @test code == 1
            @test occursin("changelog: FAILED", out) && occursin("tense: FAILED", out)
        end
    end

    @testset "format" begin
        entry = "CHANGELOG.md" => unreleased("* `f` doubles.")
        unformatted = "module Fixture\nf(x)=2x\nend\n"
        @testset "a formatted change passes" begin
            code, out = range_check([Dict(CODE, entry) => "f"])
            @test code == 0
            @test occursin("format: ok", out)
        end
        @testset "an unformatted file fails, naming the path" begin
            code, out = range_check([Dict("src/Fixture.jl" => unformatted, entry) => "f"])
            @test code == 1
            @test occursin("format: FAILED", out)
            @test occursin("    src/Fixture.jl", out)
        end
        @testset "an added file is checked" begin
            code, out = range_check([Dict("test/g.jl" => "g(x)=x\n") => "g"])
            @test code == 1
            @test occursin("    test/g.jl", out)
        end
        @testset "the head's configuration decides: its ignore pattern skips the file" begin
            config = "style = \"sciml\"\nignore = [\"src/Fixture.jl\"]\n"
            code, out = range_check([Dict("src/Fixture.jl" => unformatted,
                ".JuliaFormatter.toml" => config, entry) => "f"])
            @test code == 0
            @test occursin("format: ok", out)
        end
        @testset "an unformatted file that the range does not change passes" begin
            code, out = range_check([Dict(CODE, entry) => "f"];
                base = Dict("test/old.jl" => "g(x)=x\n"))
            @test code == 0
            @test occursin("format: ok", out)
        end
        @testset "a deletion is not checked" begin
            code, out = range_check([Dict("test/old.jl" => nothing) => "rm"];
                base = Dict("test/old.jl" => "g(x)=x\n"))
            @test code == 0
            @test occursin("format: no Julia file changes", out)
        end
        @testset "a file that does not parse fails" begin
            code, out = range_check([Dict("test/broken.jl" => "g(x) = (\n") => "broken"])
            @test code == 1
            @test occursin("    test/broken.jl", out)
        end
        @testset "the staged diff runs no format stage" begin
            repo, env = fixture([]; stage = Dict("src/Fixture.jl" => unformatted))
            code, out = check(repo, env, "staged")
            @test code == 0
            @test !occursin("format", out)
        end
    end

    @testset "staged" begin
        @testset "a hit in the staged diff warns and passes" begin
            repo, env = fixture([]; stage = Dict("README.md" => "# Fixture\n\nGoing forward, call `g`.\n"))
            code, out = check(repo, env, "staged")
            @test code == 0
            @test occursin("tense: 1 hit(s) — advisory", out)
            @test occursin("README.md:3: going forward:", out)
        end
        @testset "a change of src/ without an entry passes the staged stages" begin
            repo, env = fixture([]; stage = Dict(CODE))
            code, out = check(repo, env, "staged")
            @test code == 0
            @test !occursin("changelog", out)
        end
        @testset "the staged stages read the index, not the working tree" begin
            repo, env = fixture([]; stage = Dict("README.md" => "# Fixture\n\nClean.\n"))
            write(joinpath(repo, "README.md"), "# Fixture\n\nPreviously dirty.\n")
            code, out = check(repo, env, "staged")
            @test code == 0
            @test occursin("tense: ok", out)
        end
    end

    @testset "usage" begin
        repo, env = fixture([])
        for args in ((), ("range", "main"), ("range", "", "topic"), ("all",))
            code, out = check(repo, env, args...)
            @test code == 2
            @test occursin("usage: check.jl", out)
        end
    end

    @testset "included, it runs nothing" begin
        m = Module()
        Base.include(m, SCRIPT)
        @test isdefined(m, :range_stages) && isdefined(m, :staged_stages)

        @testset "added_lines preserves prefixes, spaces and quoted paths" begin
            repo, env = fixture([
                Dict(
                    "src/a\"b.jl" => "x = 1\ny = 2\n",
                    "src/a b.jl" => "z = 3\n",
                ) => "special filenames",
            ])
            run(pipeline(setenv(`git -C $repo config diff.noprefix true`, env); stdout = devnull))
            got = cd(repo) do
                withenv(env...) do
                    Base.invokelatest(m.added_lines, Base.invokelatest(m.range_diff, "main", "topic"))
                end
            end
            @test got == Dict("src/a\"b.jl" => [1:2], "src/a b.jl" => [1:1])
        end

        @testset "added_lines ignores +++ lines inside hunk content" begin
            base_text = join(["line $i" for i in 1:12], "\n") * "\n"
            new_text = join(
                [
                    "line 1",
                    "++ b/decoy.jl",
                    "++ not-a-header",
                    "line 2",
                    "line 3",
                    "line 4",
                    "line 5",
                    "line 6",
                    "line 7",
                    "line 8",
                    "line 9",
                    "line 10",
                    "line 11",
                    "later_added = 1",
                    "line 12",
                ],
                "\n",
            ) * "\n"
            repo, env = fixture(
                [Dict("src/real.jl" => new_text) => "header-like content before second hunk"];
                base = Dict("src/real.jl" => base_text),
            )
            got = cd(repo) do
                withenv(env...) do
                    Base.invokelatest(m.added_lines, Base.invokelatest(m.range_diff, "main", "topic"))
                end
            end
            @test got == Dict("src/real.jl" => [2:3, 14:14])
        end
    end
end
