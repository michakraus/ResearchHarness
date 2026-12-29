# Run a package's tests — the whole suite, a group, or only the test files a diff can reach — and
# print a short verdict. The exit status is the tests' status, so a caller never needs `$?`.
#
#   julia --startup-file=no run-tests.jl <package> [--jobs <n>] [affected [<base>] | select [<base>] | full | list | <unit> ...]
#
# The package's tests are in the layout of the test convention, in its serial or its parallel form,
# which `test-layout.jl` checks and parses; this script reads the layout through the same parser,
# the files of the parallel form from its table `TESTS`. A repository in another layout
# is refused, with the violations that make it one, and only `full` runs there.
#
# `affected` (the default, base `origin/main`) selects the test files of its groups that the diff against
# the base and the uncommitted changes can reach, by the mirror of the convention: `src/<path>.jl`
# selects `test/<path>.jl`, every test file of its directory, the test files of the directories
# above it that mirror no source file, and every file under `test/integration/` and `test/verification/`. A
# change under `ext/` selects the last two. A changed test file selects itself, a changed helper
# the test files that include it, and a changed `runtests.jl` its whole groups. The quality files
# run with any selection. A changed `Project.toml` or `test/Project.toml` runs `full`.
# `select` prints what `affected` would run, and runs nothing; where that is `full`, it also lists
# the test files that the rest of the diff reaches, which `mutate.jl` and `pins.jl` take as their
# default units. `full` runs `Pkg.test()`. `list` prints the test files, their groups and their
# labels.
# A `<unit>` is a group (`core`, `slow`, `doctests`, `metal`, `cuda`, `broken`, or a group of
# `test/ci-groups.toml`), the path of a test file, or a substring of a testset label. The path is
# relative to `test/` (`utils.jl`), to the package root (`test/utils.jl`), or absolute. A unit
# that names no test file is an error. The groups of `affected` are `core`, or every group of
# `test/ci-groups.toml` but `slow`, so it never runs `doctests`.
#
# A selection runs in one fresh process through `TestEnv`, which builds the test environment
# outside the package directory, each file in its own module under a `@testset` of its label, and
# each file timed once. A file's time is cold, compilation included, in the order of
# `runtests.jl`. A run of the group `core` reports each `core` file above the 60 s limit of the test
# convention (rule D6 of test-layout.jl); a named or `affected` run reports none, because its first file pays the compilation that
# the files before it pay in a `core` run. The report is advice: the exit status stays the tests'.
# The run prints the load average at its start.
# It runs with the `--check-bounds` that `Pkg.test()` of the same Julia uses — `yes` up to 1.12, the
# calling session's `auto` from 1.13 — so a selection and a suite beside it share the precompile
# images; a job with other flags would invalidate them. The log goes to ~/Research/.scratch/tests/.
#
# `--jobs <n>` runs the selection in n worker processes, or one per file where there are fewer,
# with the same flags and the same precompile images. Each worker takes the next file that no
# worker has taken, in the order of `runtests.jl`, so each file runs once, in its own module under
# a `@testset` of its label. The run passes where every worker passes. The log holds each worker's
# output under a line that names it, and the times file names each file's worker; a file's time
# is cold in its worker. A `core` run with `--jobs` gives no D6 verdict, because a file's time in
# a worker is not its cold time in the order of `runtests.jl`. `full` with `--jobs` runs the files
# of `Pkg.test()`, those of the groups of an empty `ARGS`, the same way, so it needs the layout of
# the convention. On the parallel form of `runtests.jl`, `full --jobs <n>` runs one
# `Pkg.test(; test_args = ["--jobs=<n>"])` instead, whose ParallelTestRunner starts the n workers;
# a selection runs in this script's own driver on either form. `--jobs 1` is the run without it.
#
# Where another minor version of Julia resolved `Manifest.toml` or `test/Manifest.toml` — a run of
# `julia +1.11 run-tests.jl` on a worktree that 1.13 resolved — the run goes to a copy without that
# manifest under ~/Research/.scratch/tests/copies/, removed after the run. Pkg would otherwise
# resolve the manifest again and write it into the package. The selection comes from the package.
#
# With RUN_TESTS_STATE=<file>, a path where no file is, the test process records in that file how
# far it came (`state_code`). Exit 1 alone does not say whether a test ran, so mutate.jl and pins.jl
# read the file.

include(joinpath(@__DIR__, "test-layout.jl"))
# copy-tree.jl defines a `main` of its own
module CopyTree
include(joinpath(@__DIR__, "copy-tree.jl"))
end
using .CopyTree: copy_tree, left_out

# The harness's Julia environment, which `harness install --apply` instantiates from
# Project.toml; first in LOAD_PATH, so no caller needs `--project`. The driver below appends it.
const HARNESS_ENV = get(ENV, "RESEARCH_HARNESS_JULIA", joinpath(homedir(), ".local", "share", "research-harness", "julia"))
HARNESS_ENV in LOAD_PATH || pushfirst!(LOAD_PATH, HARNESS_ENV)

using Dates

# Pkg 1.10–1.12 start the test process with --check-bounds=yes; Pkg 1.13 passes the session's own.
const CHECKBOUNDS = VERSION < v"1.13" ? `--check-bounds=yes` : ``

# D6: what a `core` file may cost cold, compilation included, in seconds. RUN_TESTS_BUDGET sets
# another, for the tests of this script; `main` reads it.
const BUDGET = 60.0

const PLAN = "Unify the test suites"

"""
The manifests of `pkg` that another minor version of Julia resolved, relative to `pkg`. Pkg
resolves such a manifest again and writes it back, so a run on this Julia goes to a copy without it.
"""
function foreign_manifests(pkg)
    own = "$(VERSION.major).$(VERSION.minor)."
    filter(["Manifest.toml", "test/Manifest.toml"]) do m
        f = joinpath(pkg, m)
        isfile(f) && !startswith(string(get(TOML.parsefile(f), "julia_version", "")), own)
    end
end

"The test files that `runtests.jl` lists, as `Entry` values of `test-layout.jl`."
units(pkg) = layout(pkg).entries

"""
The violations that make the test layout of `pkg` another layout than the convention's: those of
D1 and D2, and those of D5 about `runtests.jl`. Empty where the layout is the convention's.
"""
function refusal(pkg)
    filter(violations(pkg)) do l
        tag = match(r"\[(\w+)\]", l).captures[1]
        tag in ("D1", "D2") || (tag == "D5" && !occursin("reads ARGS or ENV", l))
    end
end

"The files that `file` includes, directly or through another include, as absolute paths."
function reach(file, seen = Set{String}())
    ast = isfile(file) ? parsefile(file) : nothing
    ast === nothing && return seen
    for ex in collect_exprs(ex -> ex.head === :call && ex.args[1] === :include, ast)
        length(ex.args) == 2 && ex.args[2] isa String || continue
        p = normpath(joinpath(dirname(file), ex.args[2]))
        p in seen || (push!(seen, p); reach(p, seen))
    end
    return seen
end

gitlines(pkg, args...) = filter(!isempty, split(read(`git -C $pkg -c core.quotePath=false $args`, String), '\n'))

function changed(pkg, base)
    committed = gitlines(pkg, "diff", "--name-only", "$base...HEAD")
    worktree = [strip(l[4:end]) for l in gitlines(pkg, "status", "--porcelain", "--untracked-files=all")]
    return unique(vcat(committed, [split(p, " -> ")[end] for p in worktree]))
end

"""
The groups that `affected` selects from: `core`, or every group of `test/ci-groups.toml` but
`slow`, where a repository moves fast files of `core` into groups of their own.
"""
affected_groups(pkg) = setdiff(default_groups(pkg), ["slow"])

"A changed `Project.toml` or `test/Project.toml` can break any test file."
project_changed(paths) = any(p -> p in ("Project.toml", "test/Project.toml"), paths)

"""
The test files of `groups` that a change of `paths`, relative to `pkg`, can reach, and why each
is chosen; or `:full` where a `Project.toml` changed.
"""
affected(pkg, entries, paths; groups = affected_groups(pkg)) =
    project_changed(paths) ? :full : reached(pkg, entries, paths; groups)

"""
The test files of `groups` that a change of `paths`, relative to `pkg`, can reach by the mirror,
and why each is chosen, whatever else changed.
"""
function reached(pkg, entries, paths; groups = affected_groups(pkg))
    t, src = joinpath(pkg, "test"), joinpath(pkg, "src")
    runnable = filter(e -> e.group in groups, entries)
    rel(e) = relpath(e.path, t)
    top(e) = first(splitpath(rel(e)))
    pick, why = Entry[], String[]
    add(e, r) = e in pick || (push!(pick, e); push!(why, "test/$(rel(e)) — $r"))
    whole(p) = foreach(e -> top(e) in ("integration", "verification") &&
                           add(e, "tests the whole package, $p changed"), runnable)
    for p in paths
        endswith(p, ".jl") || continue
        if p == "test/runtests.jl"
            foreach(e -> add(e, "runtests.jl changed"), runnable)
        elseif startswith(p, "test/")
            abs = normpath(joinpath(pkg, p))
            foreach(e -> e.path == abs && add(e, "changed"), runnable)
            foreach(e -> abs in reach(e.path) && add(e, "includes $p"), runnable)
        elseif startswith(p, "src/")
            r = relpath(joinpath(pkg, p), src)
            d = dirname(r)
            for e in runnable
                de = dirname(rel(e))
                if rel(e) == r
                    add(e, "mirrors $p")
                elseif top(e) in OWN_DIRS
                    continue
                elseif de == d
                    add(e, "tests the files of src/$(isempty(de) ? "" : de * "/"), $p changed")
                elseif !isfile(joinpath(src, rel(e))) &&
                       (isempty(de) || startswith(d, de * "/"))
                    add(e, "tests the files of src/$(isempty(de) ? "" : de * "/"), $p changed")
                end
            end
            whole(p)
        elseif startswith(p, "ext/")
            whole(p)
        end
    end
    if any(p -> endswith(p, ".jl"), paths)
        foreach(e -> top(e) == "quality" && add(e, "quality check"), runnable)
    end
    return pick, why
end

"""
The absolute path that the unit `a` names, where `t` is the package's `test/`: `a` relative to
`test/` where that is a file, else relative to the package root; an absolute `a` is itself.
"""
function unit_path(t, a)
    p = normpath(joinpath(t, a))
    isfile(p) ? p : normpath(joinpath(dirname(t), a))
end

"The test files that the units name: a group, a path, or part of a label."
function named(entries, args; groups = GROUP_NAMES)
    filter(entries) do e
        any(args) do a
            a in groups ? e.group == a :
            unit_path(dirname(e.file), a) == e.path || occursin(a, string(e.label))
        end
    end
end

"""
The code that records in the file `state` how far the test process of `pkg` came. The process runs
it in the test environment, before the first test:

  * no file: the test environment did not load, so no test ran;
  * `began`: the tests began. A process that a signal ends leaves this state too;
  * `unloaded`: the process failed, and the package does not load, so no test saw its code. The
    callback runs after a load that succeeds. A failing process that never loaded the package, such
    as one whose units test it in a process of their own, tries the load at its exit, in a new
    process: a second load of a package whose `__init__` failed gives no error in the same one.

The workers of a `--jobs` run share the file: a worker that starts late keeps an `unloaded`.
A project whose `Project.toml` lacks `uuid` or `name` (such as an experiment repository) still
writes `began` and skips the package-load callback.
"""
function state_code(pkg, state)
    project_file = joinpath(pkg, "Project.toml")
    project = isfile(project_file) ? TOML.parsefile(project_file) : Dict{String, Any}()
    if !(haskey(project, "uuid") && haskey(project, "name"))
        return "isfile($(repr(state))) || write($(repr(state)), \"began\")\n"
    end
    id = "Base.PkgId(Base.UUID($(repr(project["uuid"]))), $(repr(project["name"])))"
    return """
    let loaded = Ref(false), load = `\$(Base.julia_cmd()) --startup-file=no --project=\$(Base.active_project()) -e $(repr("Base.require($id)"))`
        isfile($(repr(state))) || write($(repr(state)), "began")
        push!(Base.package_callbacks, key -> (key == $id && (loaded[] = true); nothing))
        atexit() do code
            code == 0 || loaded[] || success(load) || write($(repr(state)), "unloaded")
        end
    end
    """
end

"""
The script that runs `entries` in one process. As worker `worker` of a `--jobs` run, it runs each
file whose claim, a directory under `claims`, it makes first, and names itself in the log and in
each line of `times`. The workers resolve the test environment one at a time, under a lock beside
`claims`.
"""
function driver(pkg, entries, times; worker = nothing, claims = nothing)
    t = joinpath(pkg, "test")
    io = IOBuffer()
    # TestEnv from the harness environment, last in LOAD_PATH: the package under test comes
    # first, so its own dependencies win.
    println(io, "$(repr(HARNESS_ENV)) in LOAD_PATH || push!(LOAD_PATH, $(repr(HARNESS_ENV)))")
    if worker === nothing
        println(io, "using TestEnv; TestEnv.activate(); using Test")
    else
        # one worker at a time resolves the test environment, which may write the package's manifest
        println(io, "using TestEnv, FileWatching.Pidfile")
        println(io, "mkpidlock(TestEnv.activate, $(repr(joinpath(dirname(claims), "activate.pid"))); stale_age = 600)")
        println(io, "using Test")
    end
    haskey(ENV, "RUN_TESTS_STATE") && print(io, state_code(pkg, ENV["RUN_TESTS_STATE"]))
    println(io, "const TIMES = open($(repr(times)), \"w\")")
    println(io, "fresh() = Core.eval(Main, :(module \$(gensym(:Unit)) using Test end))")
    # `mkdir` fails with EEXIST where the directory exists, so exactly one worker claims each
    # file; any other failure stops the worker
    worker === nothing ||
        println(io, "claim(i) = try mkdir(joinpath($(repr(claims)), string(i))); true catch e; e isa Base.IOError && e.code == Base.UV_EEXIST || rethrow(); false end")
    println(io, "@testset $(repr(worker === nothing ? "selected" : "selected, worker $worker")) begin")
    for (i, e) in enumerate(entries)
        label, path, rel = string(e.label), e.path, relpath(e.path, t)
        tail = worker === nothing ? "" : ", '\\t', \"worker $worker\""
        worker === nothing ||
            println(io, "    if claim($i)\n    println($(repr("worker $worker: test/$rel"))); flush(stdout)")
        println(io, "    @testset $(repr(label)) begin")
        println(io, "        t = @elapsed Base.include(fresh(), $(repr(path)))")
        println(io, "        println(TIMES, $(repr(something(e.group, ""))), '\\t', $(repr(rel)), '\\t', t$tail)")
        println(io, "        flush(TIMES)")
        println(io, "    end")
        worker === nothing || println(io, "    end")
    end
    println(io, "end")
    return String(take!(io))
end

"""
The test files that `Pkg.test()` runs: those of the groups of an empty `ARGS`, `default`, and
`metal` on Apple silicon, as D5 writes `GROUPS`. `default` is `core` and `slow`, or the groups of
`test/ci-groups.toml`.
"""
function suite(entries; default = DEFAULT_GROUPS)
    groups = Sys.isapple() && Sys.ARCH === :aarch64 ? [default; "metal"] : default
    filter(e -> e.group in groups, entries)
end

"The entries of `sel` in the order of `entries`, the order of `runtests.jl`."
in_order(sel, entries) = filter(in(sel), entries)

"""
Run `cmds` side by side, worker `k`'s output into `worker-<k>.log` in `work`; then write `log`,
each worker's output under a line that names it. True where every worker passed.
"""
function run_workers(cmds, log, work)
    logs = [joinpath(work, "worker-$k.log") for k in eachindex(cmds)]
    ios = [open(l, "w") for l in logs]
    ps = [start(ignorestatus(c), io) for (c, io) in zip(cmds, ios)]
    foreach(wait, ps)
    foreach(close, ios)
    open(log, "w") do io
        for (k, l) in enumerate(logs)
            println(io, "\n── worker $k, exit $(ps[k].exitcode), signal $(ps[k].termsignal) ──")
            write(io, read(l))
        end
    end
    # `success`: a worker that a signal ends has exit code 0
    return all(success, ps)
end

"Seconds from the end of this script to the SIGKILL of the test processes that still run."
const GRACE = 10

"""
Start `cmd` with its output to `io`, as the leader of a process group of its own, beside a
watchdog that sends SIGKILL to the group `GRACE` seconds after this script ends, where the group
still runs. A julia that gets SIGTERM inside a test run can hang in its exit for good, and a
caller's timeout that ends this script alone leaves the test process running.
"""
function start(cmd, io)
    p = run(pipeline(detach(cmd); stdout = io, stderr = io); wait = false)
    g, me = getpid(p), getpid()
    # `kill -s <signal> --`: dash, the /bin/sh of Debian and Ubuntu, reads the `--` after `-0` or
    # `-KILL` as a process ID and fails, so the watchdog would end at once
    watch = "trap '' HUP INT TERM; while kill -s 0 -- -$g 2>/dev/null; do " *
            "kill -0 $me 2>/dev/null || { sleep $GRACE; kill -s KILL -- -$g 2>/dev/null; exit 0; }; sleep 1; done"
    run(pipeline(detach(`/bin/sh -c $watch`); stdin = devnull, stdout = devnull, stderr = devnull); wait = false)
    return p
end

"The `core` files of a times file whose time, cold, is above the budget."
function over_budget(times; budget = BUDGET)
    out = String[]
    isfile(times) || return out
    for l in readlines(times)
        group, rel, t = split(l, '\t')
        group == "core" && parse(Float64, t) > budget &&
            push!(out, "D6: test/$rel runs $(round(parse(Float64, t); digits = 1)) s cold, above the $(round(Int, budget)) s of a core file")
    end
    return out
end

noise(l) = occursin(r"EMFILE|FolderMonitor|Revise|^\s*\[\d+\]|^\s*@ |UNHANDLED TASK ERROR", l)

function summarise(log)
    lines = filter(!noise, readlines(log))
    out, i = String[], 1
    while i <= length(lines)
        l = lines[i]
        if startswith(l, "Test Summary:")
            j = i
            while j <= length(lines) && !isempty(strip(lines[j])) && !startswith(lines[j], "ERROR")
                j - i < 25 ? push!(out, lines[j]) : j - i == 25 && push!(out, "  ⋮ (the log has the rest)")
                j += 1
            end
            i = j
        elseif occursin(r"(Test Failed|Error During Test) at", l) && count(x -> occursin(r"(Test Failed|Error During Test) at", x), out) < 10
            append!(out, lines[i:min(i + 11, end)]); push!(out, "  ⋮")
            i += 12
        else
            occursin(r"^ERROR:|tests passed|errored during testing", l) && push!(out, l)
            i += 1
        end
    end
    return out
end

function main(args)
    isempty(args) && (println(stderr, "usage: run-tests.jl <package> [--jobs <n>] [affected [<base>] | select [<base>] | full | list | <unit> ...]"); return 2)
    pkg = abspath(expanduser(args[1]))
    rest = collect(args[2:end])
    jobs = 1
    k = findfirst(==("--jobs"), rest)
    if k !== nothing
        n = k < length(rest) ? tryparse(Int, rest[k + 1]) : nothing
        n isa Int && n >= 1 || (println(stderr, "`--jobs` needs a whole number of workers, 1 or more."); return 2)
        jobs = n
        deleteat!(rest, k:(k + 1))
    end
    mode = isempty(rest) ? "affected" : rest[1]
    # a flag is no git revision, and `git diff` would read it as an option of its own
    if mode in ("affected", "select") && length(rest) >= 2 && startswith(rest[2], "-")
        println(stderr, "`$(rest[2])` is no base of `$mode`: a base is a git revision, such as origin/main. ",
            "`run-tests.jl $(args[1]) select` lists what `affected` would run.")
        return 2
    end
    name = basename(rstrip(pkg, '/'))
    budget = parse(Float64, get(ENV, "RUN_TESTS_BUDGET", string(BUDGET)))
    # `full` with workers runs the convention's file list, which only its layout has
    if mode != "full" || jobs > 1
        stop = refusal(pkg)
        if !isempty(stop)
            println(stderr, "$name: the tests are not in the layout of the test convention (the plan \"$PLAN\"), ",
                "and run-tests.jl reads no other. `test-layout.jl --check` reports:")
            foreach(l -> println(stderr, "  ", l), stop)
            println(stderr, "Only `run-tests.jl $(args[1]) full`, Pkg.test(), runs on this layout.")
            return 2
        end
    end
    entries = mode == "full" && jobs == 1 ? Entry[] : units(pkg)
    t = joinpath(pkg, "test")
    if mode == "list"
        for e in entries
            println(rpad(relpath(e.path, t), 50), rpad(something(e.group, "none"), 9), e.label)
        end
        return 0
    end
    paths = mode in ("affected", "select") ? changed(pkg, length(rest) >= 2 ? rest[2] : "origin/main") : String[]
    sel, why = if mode == "full"
        :full, ["requested"]
    elseif mode in ("affected", "select")
        a = affected(pkg, entries, paths)
        a === :full ? (:full, ["Project.toml changed"]) : a
    else
        none = filter(a -> isempty(named(entries, [a]; groups = group_names(pkg))), rest)
        if !isempty(none)
            println(stderr, "$name: no test file is the group, the path or the label of ",
                join(none, ", "), ". A path is relative to `test/` or to the package, or absolute. ",
                "`run-tests.jl $(args[1]) list` shows them.")
            return 2
        end
        pick = named(entries, rest; groups = group_names(pkg))
        pick, ["named"]
    end
    # the parallel form runs its own workers, which take `--jobs=<n>` through Pkg.test(); in the
    # serial form, workers run the files of Pkg.test() through TestEnv, as they run any selection
    test_args = String[]
    if sel === :full && jobs > 1
        if layout(pkg).form === :parallel
            test_args = ["--jobs=$jobs"]
        else
            sel = suite(entries; default = default_groups(pkg))
            why = [why; "the files of Pkg.test()"]
        end
    end
    # `affected` adds files in the order of the diff's paths; the workers take them in this order
    jobs > 1 && sel !== :full && (sel = in_order(sel, entries))
    dir = expanduser("~/Research/.scratch/tests")
    mkpath(dir)
    # the process ID keeps apart two runs of packages of one name, started in one second
    stamp = Dates.format(now(), "yyyymmdd-HHMMSS") * "-$(getpid())"
    log = joinpath(dir, "$name-$stamp-$(mode in ("full", "affected", "select") ? mode : "named").log")
    times = joinpath(dir, "$name-$stamp-times.tsv")
    runs = mode != "select" && (sel === :full || !isempty(sel))
    foreign = runs ? foreign_manifests(pkg) : String[]
    root = pkg
    if !isempty(foreign)
        root = mktempdir(mkpath(joinpath(dir, "copies")); prefix = name * "-")
        copy_tree(pkg, root, foreign)
        println("$name: ", join(foreign, " and "), " is resolved by another Julia than $VERSION, ",
            "so the run uses a copy without it")
        into = p -> joinpath(root, relpath(p, pkg))
        sel === :full || (sel = [Entry(into(e.path), e.kind, e.label, e.group, into(e.file), e.line)
                                 for e in sel])
    end
    if sel === :full
        call = isempty(test_args) ? "Pkg.test()" : "Pkg.test(; test_args = $(repr(test_args)))"
        if haskey(ENV, "RUN_TESTS_STATE")
            hook = joinpath(dir, "$name-$stamp-state.jl")
            write(hook, state_code(root, ENV["RUN_TESTS_STATE"]))
            call = "Pkg.test(; test_args = $(repr(test_args)), julia_args = $(repr(["--load=$hook"])))"
        end
        cmd = `$(Base.julia_cmd()) --startup-file=no --project=$root -e "using Pkg; $call"`
        println("$name: full suite, $call — ", join(why, "; "))
        # the files that the rest of the diff reaches: the default units of mutate.jl and pins.jl
        if mode == "select"
            pick, reasons = reached(pkg, entries, paths)
            isempty(pick) || println("$name: the rest of the diff reaches $(length(pick)) test files")
            foreach(w -> println("  ", w), reasons)
        end
    elseif isempty(sel)
        println("$name: no test file is reachable from the diff. Nothing ran.")
        return 0
    else
        if Base.identify_package("TestEnv") === nothing
            println(stderr, "TestEnv is not installed for Julia $VERSION, so no selection can run; `full` can. ",
                    "Install the harness environment with: harness install --apply")
            return 3
        end
        workers = min(jobs, length(sel))
        command(drv) = `$(Base.julia_cmd()) --startup-file=no $CHECKBOUNDS --project=$root $drv`
        if jobs == 1
            drv = joinpath(dir, "$name-$stamp-driver.jl")
            write(drv, driver(root, sel, times))
            cmd = command(drv)
        elseif mode != "select"
            # the run's own directory, so two runs started in one second share no worker's file
            work = mktempdir(dir; prefix = "$name-$stamp-workers-", cleanup = false)
            claims = mkpath(joinpath(work, "claims"))
            wtimes = [joinpath(work, "times-worker-$k.tsv") for k in 1:workers]
            cmds = map(1:workers) do k
                drv = joinpath(work, "driver-worker-$k.jl")
                write(drv, driver(root, sel, wtimes[k]; worker = k, claims))
                command(drv)
            end
        end
        groups = unique(something(e.group, "none") for e in sel)
        println("$name: $(length(sel)) of $(count(e -> something(e.group, "none") in groups, entries)) test files in ",
            join(groups, ", "), ", Julia $VERSION", jobs == 1 ? "" : ", in $workers workers")
        foreach(w -> println("  ", w), why)
    end
    mode == "select" && return 0
    println("load average ", join(round.(Sys.loadavg(); digits = 2), " "), " at the start")
    t0 = time()
    # one process: a selection without workers, or Pkg.test(), whose runner has its own
    ok = if sel === :full || jobs == 1
        p = open(log, "w") do io
            q = start(ignorestatus(cmd), io)
            wait(q)
            q
        end
        success(p)
    else
        passed = run_workers(cmds, log, work)
        # one times file, worker by worker
        write(times, join(read.(filter(isfile, wtimes), String)))
        rm(work; recursive = true)
        passed
    end
    root == pkg || rm(root; recursive = true, force = true)
    println("\n", ok ? "PASS" : "FAIL", " in ", round(Int, time() - t0), " s — log: ", log)
    foreach(println, summarise(log))
    # the cold time is D6's measure only in a run of the group `core`, in one process
    if mode ∉ ("affected", "select") && "core" in rest
        jobs == 1 ? foreach(println, over_budget(times; budget)) :
        println("No D6 verdict: with --jobs $jobs, a file's time in a worker is not its cold time in the order of runtests.jl.")
    end
    return ok ? 0 : 1
end

# Exit 0: the tests pass. 1: a test fails or errors. 2: bad arguments, a unit that names no test
# file, or a layout that is not the convention's. 3: this script failed, and nothing is known
# about the tests.
if abspath(PROGRAM_FILE) == @__FILE__
    exit(try
        main(ARGS)
    catch e
        showerror(stderr, e, catch_backtrace())
        3
    end)
end
