# The gate of a head: the checks that a script can run before a critic, in one short report.
#
#   julia --startup-file=no gate.jl <package> <out-dir> [--base <ref>] [--quick] [--named <list>]... [--units <unit>]... [--jobs <n>] [--no-sweep]
#
# In this order, the cheap steps first, each step that runs a program with its output in a log
# under <out-dir>:
#
#   static     the stages `changelog` and `tense` of githooks/check.jl on <base>...HEAD, and the
#              ast-grep rules, as githooks/pre-commit.jl runs them, on the .jl files of that range:
#              a stage that fails, or a hit of severity `error` on a line that the range adds, fails;
#              every other hit is information; without a verdict of ast-grep, no verdict
#   format     JuliaFormatter, with the package's .JuliaFormatter.toml, on the same .jl files; a file
#              that does not parse fails
#   dispatch   dispatch-delta.jl <package> <base>: a new ambiguity, piracy, abstract field, stale
#              explicit import or undocumented public name fails; added methods, new JET reports,
#              uses of removed names and dependency drift are information
#   doctests   run-tests.jl <package> doctests, where the range changes a file under src/, ext/ or
#              docs/, or README.md, and test/quality/doctests.jl exists; else information
#   tests      run-tests.jl <package> affected: the test files the diff reaches, and test/quality/
#              without the doctests
#   named      mutate.jl --warm on a copy of each <list>, with the units that test the files its
#              mutants edit: the totals, the units, and each mutant that is not CAUGHT
#   generated  mutants.jl against <base>, then mutate.jl --warm --jobs <n> (4 by default): the totals,
#              and the survivors grouped by line; information for the critic, not a failure
#
# and writes <out-dir>/gate.md. `--quick` runs the first four steps only, and takes no `--named`.
# The .jl files of the range are those that it adds or changes, a renamed file under its new path.
# The units of a named list are the mirrors of the test convention:
# `<path>.jl`, any split sibling `<dir>/<stem>_*.jl` whose own `src/` file does not exist, and any
# `verification/<stem>.jl` or `verification/<stem>_*.jl` for each `src/<path>.jl` that a mutant
# edits, among the test files registered in `runtests.jl`. A file
# with no mirror gets the test files, of any group, that name a function whose method a mutant
# there changes; where none does, those that name a function of the package that calls one; where
# none does, those that name a name that it alone defines; where none does, those that
# run-tests.jl's `affected` selects for it alone (`named_units`), and the step says so.
# Where that leaves a file with no unit, the list runs with mutate.jl's default units, those that
# the diff against origin/main reaches. `--units` (repeatable) gives the units of every named list
# instead. The generated sweep runs with mutate.jl's default units. A list is copied into
# <out-dir> first, so that its result file is the gate's, and no earlier run's verdict is kept.
#
# Exit 0: every step that can fail passes. 1: one fails. 2: bad arguments. 3: a step gave no
# verdict, and no other failed.

# The harness's Julia environment, which `harness install --apply` instantiates from
# Project.toml; first in LOAD_PATH, so no caller needs `--project`.
let env = get(ENV, "RESEARCH_HARNESS_JULIA", joinpath(homedir(), ".local", "share", "research-harness", "julia"))
    env in LOAD_PATH || pushfirst!(LOAD_PATH, env)
end
using JSON: JSON
using JuliaFormatter: JuliaFormatter
using JuliaSyntax: JuliaSyntax

const SCRIPTS = @__DIR__
julia_cmd(script, args...) = `$(Base.julia_cmd()) --startup-file=no $(joinpath(SCRIPTS, script)) $args`

module Mutate
include(joinpath(@__DIR__, "mutate.jl"))
end

# The stages of CI on a range, and those of the pre-commit hook. Each file defines its functions and
# runs nothing when it is included, and both define `added_lines`, so each has a module of its own.
module Check
include(joinpath(@__DIR__, "..", "githooks", "check.jl"))
end
module Hook
include(joinpath(@__DIR__, "..", "githooks", "pre-commit.jl"))
end

"The steps of a run, in their order: with `quick`, only those that run no test but the doctests."
function step_names(quick)
    cheap = ["static", "format", "dispatch", "doctests"]
    return quick ? cheap : [cheap; "tests"; "named"; "generated"]
end

"One step of the gate: its name, verdict (PASS, FAIL, UNKNOWN or INFO), numbers, detail lines, time and log."
struct Step
    name::String
    verdict::String
    numbers::String
    detail::Vector{String}
    secs::Float64
    log::String
end

"""
Run `cmd` with its output into `log`; return the exit code, the output and the time. The exit code
of a run that a signal ends is 128 + the signal, as a shell reports it.
"""
function logged(cmd, log)
    t = @elapsed p = open(io -> run(pipeline(ignorestatus(cmd); stdout = io, stderr = io)), log, "w")
    return p.termsignal == 0 ? p.exitcode : 128 + p.termsignal, read(log, String), t
end

"The .jl files that a range adds or changes, from the (status, path) pairs of `Check.changed`."
range_jl(pairs) = [p for (s, p) in pairs if s != "D" && endswith(p, ".jl")]

"The value of `f()`, a stage of check.jl, and what it prints to stdout, without the colour codes."
function captured(f)
    return mktemp() do _, io
        value = redirect_stdout(f, io)
        seekstart(io)
        return value, replace(read(io, String), r"\e\[[\d;]*m" => "")
    end
end

"""
The hits of `ast-grep scan --inspect entity --json=stream`, from its exit code, stdout and stderr,
or the reason why the run gives no verdict. ast-grep exits 1 when it reports an `error`, so the
exits 0 and 1 both give one.
"""
function scan_hits(code, out, err)
    code in (0, 1) || return "ast-grep exited with status $code"
    occursin(r"^ERROR:"m, err) &&
        return "ast-grep could not read a file of the range"
    (occursin(r"^sg: entity\|file\|.*: skipped="m, err) ||
     any(m -> parse(Int, m[1]) > 0, eachmatch(r"skippedFileCount=(\d+)", err))) &&
        return "ast-grep skipped a file of the range"
    counts = [parse(Int, m[1]) for m in eachmatch(r"appliedRuleCount=(\d+)", err)]
    (!isempty(counts) && all(>(0), counts)) ||
        return "ast-grep applied no rule to the files of the range"
    hits = [Hook.hit(JSON, l) for l in split(out, '\n'; keepempty = false)]
    return any(isnothing, hits) ? "its output is not one JSON object per line" : hits
end

"""
Run the ast-grep rules on `files`, paths from the repository's root `root`, with the output into
`log`. Return the hits, the reason why there is no verdict, or `nothing` where `files` is empty and
nothing runs. `dirty` holds the files that differ from HEAD on disk, where ast-grep reads them; it
is `nothing` when git cannot list them.
"""
function ast_grep(root, files, dirty, log; seconds = 60)
    isempty(files) && return nothing
    dirty === nothing && return "git cannot list the uncommitted changes"
    isempty(dirty) || return "$(join(dirty, ", ")) has uncommitted changes, so its text is not that of HEAD"
    cmd = Hook.ast_grep_command(root, files)
    cmd isa String && return cmd
    code, out, err = try
        Hook.run_boxed(cmd, seconds; apart = true)
    catch e
        e isa Base.IOError || rethrow()
        return "ast-grep could not start"
    end
    write(log, out, err)
    return code === nothing ? "ast-grep did not end after $seconds s" : scan_hits(code, out, err)
end

"""
The static step, from the (name, passes, output) of each stage of check.jl, the result `scan` of
`ast_grep`, and the line ranges `added` that the range adds to each file. FAIL when a stage fails or
a hit of severity `error` holds an added line; else UNKNOWN when `scan` is a reason; else PASS. The
other hits of severity `error`, `warning` and `hint` are information, as in the pre-commit hook.
"""
function static_step(stages, scan, added, secs, log)
    numbers = join(("$name $(passes ? "ok" : "FAILED")" for (name, passes, _) in stages), ", ")
    detail = String[]
    for (_, passes, out) in stages
        passes || append!(detail, split("FAIL: " * out, r"\s*\n\s*"; keepempty = false))
    end
    if scan === nothing
        numbers *= ", ast-grep not run: no .jl file in the range"
    elseif scan isa String
        numbers *= ", ast-grep without a verdict"
        push!(detail, "UNKNOWN: ast-grep: $scan")
    else
        fails(h) = h.severity == "error" &&
                   any(r -> !isempty(intersect(r, h.first:h.last)), get(added, h.file, UnitRange{Int}[]))
        others = filter(h -> !fails(h) && h.severity in ("error", "warning", "hint"), scan)
        line(word, h) = "$word: $(h.file):$(h.first): $(h.rule): $(h.message)"
        append!(detail, line.("FAIL", filter(fails, scan)), line.("INFO", others))
        numbers *= ", ast-grep $(count(fails, scan)) failing and $(length(others)) other hits"
    end
    verdict = any(startswith("FAIL: "), detail) ? "FAIL" : scan isa String ? "UNKNOWN" : "PASS"
    return Step("static", verdict, numbers, detail, secs, log)
end

"""
Run the static step on the range `d`, whose `.jl` files are `files`, in the repository's root, the
current directory: git, for the functions of check.jl, and ast-grep give paths from there.
"""
function run_static(d, files, log)
    secs = @elapsed begin
        stages = [("changelog", captured(() -> Check.changelog(d))...),
            ("tense", captured(() -> Check.tense(d; blocking = true))...)]
        changes = Check.git("diff", "--name-only", "-z", "--no-renames", "HEAD", "--")
        dirty = changes === nothing ? nothing : intersect(files, split(changes, '\0'))
        rules = log * ".ast-grep"
        rm(rules; force = true)
        scan = ast_grep(pwd(), files, dirty, rules)
        # where git cannot list the added lines, the stage `changelog` fails
        added = something(Check.added_lines(d), Dict{String, Vector{UnitRange{Int}}}())
    end
    write(log, (out for (_, _, out) in stages)..., isfile(rules) ? read(rules) : "")
    return static_step(stages, scan, added, secs, log)
end

"""
The verdict of a `run-tests.jl` output with its exit code, as the step `name`: the PASS or FAIL
line, and the summary after it.
"""
function tests_step(code, out, secs, log; name = "tests")
    lines = split(out, '\n')
    k = findfirst(l -> occursin(r"^(PASS|FAIL) in \d+ s", l), lines)
    code in (0, 1) && k !== nothing ||
        return Step(name, "UNKNOWN", "run-tests.jl exited $code", String.(last(lines, min(10, length(lines)))), secs, log)
    head = something(findfirst(l -> occursin(r"test files in", l), lines), k)
    summary = [String(l) for l in lines[(k + 1):end] if !isempty(strip(l))]
    return Step(name, code == 0 ? "PASS" : "FAIL", strip(lines[head]), first(summary, 40), secs, log)
end

"""
The doctests step: the verdict of `run()`, the exit code, output and time of the group `doctests`,
where the changed `paths` hold one that a doctest can read and `pkg` has a doctest file. Else
nothing runs, and the step is information.
"""
function doctests_step(pkg, paths, run, log)
    info(why) = Step("doctests", "INFO", why, String[], 0.0, "")
    any(p -> p == "README.md" || startswith(p, r"(src|ext|docs)/"), paths) ||
        return info("the range changes no file under src/, ext/ or docs/, nor README.md, so it reaches no doctest")
    isfile(joinpath(pkg, "test", "quality", "doctests.jl")) ||
        return info("no test/quality/doctests.jl, so no doctest ran")
    return tests_step(run()..., log; name = "doctests")
end

"The totals line of a `mutate.jl` output, or `nothing`."
totals(out) = (m = match(r"^(\d+ CAUGHT, .* of \d+ mutants)$"m, out); m === nothing ? nothing : m[1])

"""
The verdict of the named mutants, from `mutate.jl`'s exit code and output: PASS when every mutant
is CAUGHT, FAIL when one is SURVIVED or NO-COVERAGE, UNKNOWN when one has no verdict.
"""
function named_step(code, out, secs, log)
    t = totals(out)
    smoke = [String(l) for l in split(out, '\n') if startswith(l, "smoke:")]
    t === nothing && return Step("named", "UNKNOWN", "mutate.jl exited $code", smoke, secs, log)
    bad = [String(l) for l in split(out, '\n') if occursin(r"^(SURVIVED|NO-COVERAGE|UNKNOWN|INVALID): ", l)]
    verdict = any(l -> occursin(r"^(UNKNOWN|INVALID)", l), bad) ? "UNKNOWN" : isempty(bad) ? "PASS" : "FAIL"
    return Step("named", verdict, t, [smoke; bad], secs, log)
end

"""
The names that the top level of `text` defines: those of its functions, macros, types, constants
and globals. A qualified name defines none: `Base.show(io, x) = …` adds a method to `Base.show`.
With `qualified`, it gives its last name: `show`.
"""
function defined_names(text; qualified = false)
    K(n) = JuliaSyntax.kind(n)
    out = Set{String}()
    function name(n)
        c = JuliaSyntax.children(n)
        K(n) == JuliaSyntax.K"Identifier" && return JuliaSyntax.sourcetext(n)
        qualified && K(n) == JuliaSyntax.K"." && c !== nothing && length(c) == 2 && return name(c[2])
        # `a ⊕ b = …` defines `⊕`; `(f::F)(x) = …` adds a method to `F`, and `f` is its argument
        if K(n) == JuliaSyntax.K"call" && c !== nothing && !isempty(c)
            JuliaSyntax.is_infix_op_call(JuliaSyntax.head(n)) && return name(c[2])
            K(c[1]) == JuliaSyntax.K"::" && return nothing
        end
        K(n) in (JuliaSyntax.K"call", JuliaSyntax.K"where", JuliaSyntax.K"::", JuliaSyntax.K"curly",
            JuliaSyntax.K"<:") && c !== nothing && !isempty(c) ? name(c[1]) : nothing
    end
    function walk(n)
        c = JuliaSyntax.children(n)
        (c === nothing || isempty(c)) && return
        if K(n) in (JuliaSyntax.K"function", JuliaSyntax.K"macro", JuliaSyntax.K"struct",
            JuliaSyntax.K"abstract", JuliaSyntax.K"primitive", JuliaSyntax.K"=")
            s = name(c[1])
            s === nothing || push!(out, s)
        elseif K(n) in (JuliaSyntax.K"toplevel", JuliaSyntax.K"block", JuliaSyntax.K"module",
            JuliaSyntax.K"macrocall", JuliaSyntax.K"doc", JuliaSyntax.K"const", JuliaSyntax.K"global",
            JuliaSyntax.K"if", JuliaSyntax.K"elseif")
            foreach(walk, c)
        end
    end
    walk(JuliaSyntax.parseall(JuliaSyntax.SyntaxNode, text; ignore_errors = true))
    return out
end

"""
The functions that the edits `edits` change in the file `f` of `pkg`: the last name of each
outermost function with a body that holds an edit of `f`, as mutate.jl's smoke mutant finds them.
An edit whose `from` the file does not hold changes none.
"""
function changed_names(pkg, f, edits)
    path = joinpath(pkg, f)
    isfile(path) || return Set{String}()
    text = read(path, String)
    ats = Int[]
    for (file, from, _, at) in edits
        normpath(file) == f || continue
        k = at === nothing ? findfirst(from, text) : at
        k === nothing || push!(ats, first(k))
    end
    tree = JuliaSyntax.parseall(JuliaSyntax.SyntaxNode, text; ignore_errors = true)
    return union(Set{String}(),
        (defined_names(JuliaSyntax.sourcetext(n); qualified = true) for n in Mutate.changed_functions(tree, ats))...)
end

"The pattern of `n` as a whole word: a name that holds it, such as `n!` or `n_x`, is no use of it."
word(n) = Regex("(?<![\\w!])\\Q$n\\E(?![\\w!])")

"""
The functions of the source texts `texts` that call one of `names`: the last name of each
outermost function with a body whose body names one of `names`, and that is no method of one.
"""
function calling_names(texts, names)
    out = Set{String}()
    for text in texts, n in Mutate.changed_functions(JuliaSyntax.parseall(JuliaSyntax.SyntaxNode, text; ignore_errors = true))
        own = defined_names(JuliaSyntax.sourcetext(n); qualified = true)
        body = JuliaSyntax.sourcetext(JuliaSyntax.children(n)[2])
        isdisjoint(own, names) && any(m -> occursin(word(m), body), names) && union!(out, own)
    end
    return out
end

"""
The registered test files of `entries` (under `test`) that mirror `f` (`src/<path>.jl`, with
directory `<dir>` and basename `<stem>`): the exact mirror `<path>.jl`, any split sibling
`<dir>/<stem>_*.jl` that does not mirror another file of `src/`, and any verification mirror
`verification/<stem>.jl` or `verification/<stem>_*.jl`.
"""
function mirror_units(pkg, entries, test, f)
    m = match(r"^src/(.+)\.jl$", f)
    m === nothing && return String[]
    stem = String(m[1])
    dir = dirname(stem)
    base = basename(stem)
    exact = stem * ".jl"
    prefix = stem * "_"
    vexact = "verification/" * base * ".jl"
    vprefix = base * "_"
    out = String[]
    for e in entries
        r = relpath(e.path, test)
        if r == exact ||
           (dirname(r) == dir && startswith(r, prefix) && !isfile(joinpath(pkg, "src", r))) ||
           r == vexact ||
           (dirname(r) == "verification" && startswith(basename(r), vprefix))
            push!(out, r)
        end
    end
    return out
end

"""
The units of the named list `list` in `pkg`, and the step's detail about them. With `override`, the
units of `--units`. Else, for each file that a mutant edits, its mirrors (`mirror_units`):
`<path>.jl`, any split sibling `<dir>/<stem>_*.jl` with no `src/` file of its own, and any
`verification/<stem>.jl` or `verification/<stem>_*.jl` registered in `runtests.jl`. A file with no
mirror gets the test files that
name, themselves or in a file they include, a function that a mutant of the list changes in that
file (`changed_names`), in any group; where none does, those that name a function of `src/` or
`ext/` that calls one of them (`calling_names`), in any group; where none does, the test files of
run-tests.jl's `affected` groups that name a name that the file alone of `src/` and `ext/`
defines; where none does, the test files that `affected` selects for a change of that file alone;
and a detail line says which. Where that leaves no unit, no units, so that mutate.jl runs its
default. A list that mutate.jl refuses gets no units, and mutate.jl gives the reason.
"""
function named_units(pkg, list, override)
    isempty(override) || return override, String[]
    l = Mutate.read_list(list)
    l isa String && return String[], String[]
    edits = [e for (_, es) in l for e in es]
    files = sort(unique(normpath(e[1]) for e in edits))
    RT, test = Mutate.RunTests, joinpath(pkg, "test")
    entries = RT.units(pkg)
    mirrored = Dict(f => mirror_units(pkg, entries, test, f) for f in files)
    bare = filter(f -> isempty(mirrored[f]), files)
    isempty(bare) && return unique(vcat((mirrored[f] for f in files)...)), String[]
    groups = RT.affected_groups(pkg)
    runnable = filter(e -> e.group in groups, entries)
    texts = Dict(e.path => join((read(p, String) for p in [e.path; collect(RT.reach(e.path))] if isfile(p)), "\n")
                 for e in entries)
    sources = Dict(f => read(f, String)
                   for d in joinpath.(pkg, ("src", "ext")) if isdir(d) for (r, _, fs) in walkdir(d) for f in joinpath.(r, fs)
                   if endswith(f, ".jl"))
    defs = Dict(f => defined_names(text) for (f, text) in sources)
    naming(names) = [e for e in entries if any(n -> occursin(word(n), texts[e.path]), names)]
    quoted(names) = join(("`$n`" for n in sort!(collect(names))), ", ")
    units, why, none = String[], String[], String[]
    for f in files
        ms = mirrored[f]
        isempty(ms) || (append!(units, ms); continue)
        path = joinpath(pkg, f)
        # a test file that names a changed function, or one that calls it, is the likeliest to
        # catch the mutant, in any group, `slow` too
        changed = changed_names(pkg, f, edits)
        pick = naming(changed)
        rule = "the test files that name a function that its mutants change ($(quoted(changed)))"
        if isempty(pick) && !isempty(changed)
            callers = calling_names(values(sources), changed)
            pick = naming(callers)
            rule = "the test files that name a function that calls one that its mutants change ($(quoted(callers)))"
        end
        if isempty(pick)
            own = setdiff(get(defs, path, Set{String}()), Set(n for (g, ns) in defs if g != path for n in ns))
            pick = [e for e in runnable if any(n -> occursin(word(n), texts[e.path]), own)]
            rule = "the test files that name what it alone defines"
        end
        if isempty(pick)
            pick = first(RT.reached(pkg, entries, [f]))
            rule = "no test file names a function that its mutants change, a caller of one, or what it alone defines, so the test files that `affected` selects for it"
        end
        isempty(pick) ? push!(none, f) : push!(why, "no test/<path>.jl mirrors $f: $rule")
        append!(units, [relpath(e.path, test) for e in pick])
    end
    isempty(none) && return unique(units), why
    return String[], ["no test/<path>.jl mirrors $(join(none, ", ")), and no test file names it or is selected for it, so mutate.jl ran its default units"]
end

"The mutate.jl command of a named list: warm, with `units`, or mutate.jl's default where they are empty."
named_cmd(pkg, list, units) = julia_cmd("mutate.jl", pkg, "--warm", list, units...)

"The units of a named step, as its numbers show them."
units_text(units) = "units: " * (isempty(units) ? "mutate.jl's default" : join(units, ", "))

"""
The survivors of a mutate.jl result, one line per source line: `file:line`, and each mutant's
`from` → `to` there.
"""
function survivor_lines(result)
    r = JSON.parsefile(result)
    byname = Dict(m["name"] => m for m in r["mutants"])
    map(r["survivors_by_line"]) do s
        what = map(s["mutants"]) do n
            e = first(byname[n]["edits"])
            "`$(first(split(e["from"], '\n')))` → `$(first(split(e["to"], '\n')))`" *
            (byname[n]["verdict"] == "NO-COVERAGE" ? " (no unit runs it)" : "")
        end
        "$(s["file"]):$(s["line"]): " * join(what, "; ")
    end
end

"""
The generated sweep's step: information only, with the survivors by line, read from the result
file that mutate.jl names on its `result:` line.
"""
function generated_step(code, out, secs, log)
    t = totals(out)
    m = match(r"^result: (.+)$"m, out)
    result = m === nothing ? "" : String(m.captures[1])
    (t === nothing || !isfile(result)) && return Step("generated", "UNKNOWN", "mutate.jl exited $code", String[], secs, log)
    smoke = [String(l) for l in split(out, '\n') if startswith(l, "smoke:")]
    return Step("generated", "INFO", t, [smoke; survivor_lines(result)], secs, log)
end

"""
The verdict of `dispatch-delta.jl`, from its exit code and its `Verdict:` line: PASS on exit 0 with
`Verdict: PASS`, FAIL on exit 1 with `Verdict: FAIL`, and UNKNOWN in every other case: exit 2 or 3,
no `Verdict:` line, or a word that does not match the code, as after a signal, for which `logged`
returns 128 + the signal. The detail is the script's `FAIL:`, `UNKNOWN:` and `INFO:` lines.
"""
function dispatch_step(code, out, secs, log)
    lines = split(out, '\n')
    m = match(r"^Verdict: (\w+) — (.+)$"m, out)
    m === nothing && return Step("dispatch", "UNKNOWN", "dispatch-delta.jl exited $code",
        String.(last(lines, min(10, length(lines)))), secs, log)
    detail = [String(l) for l in lines if occursin(r"^(FAIL|UNKNOWN|INFO): ", l)]
    verdict = (code, m[1]) in ((0, "PASS"), (1, "FAIL")) ? String(m[1]) : "UNKNOWN"
    return Step("dispatch", verdict, m[2], detail, secs, log)
end

"""
The format step: each of `files`, paths from `root`, that JuliaFormatter would change, that is not on
disk, where the formatter reads it, or that the formatter cannot parse. The detail line of a file
on which the formatter throws also holds the first two lines of the error.
"""
function format_step(root, files)
    # the detail line of a file that is not formatted, else `nothing`
    function unformatted(f)
        path = joinpath(root, f)
        isfile(path) || return f
        try
            # without `throw_on_error`, a file that does not parse counts as formatted
            return JuliaFormatter.format(path; overwrite = false, throw_on_error = true) ? nothing : f
        catch e
            return "$f: " * join(first(split(sprint(showerror, e), '\n'), 2), " ")
        end
    end
    t = @elapsed bad = String[l for l in map(unformatted, files) if l !== nothing]
    return Step("format", isempty(bad) ? "PASS" : "FAIL", "$(length(bad)) of $(length(files)) files not formatted",
        bad, t, "")
end

"The gate's verdict over its steps: FAIL before UNKNOWN before PASS; INFO counts as PASS."
function verdict(steps)
    vs = [s.verdict for s in steps]
    "FAIL" in vs && return "FAIL", 1
    "UNKNOWN" in vs && return "UNKNOWN", 3
    return "PASS", 0
end

"The title of the report, which says what a quick run leaves out."
title(pkg, head, base, quick) = "$(basename(pkg)) at $head, base $base" *
                                (quick ? ", --quick: $(join(step_names(true), ", ", " and ")) only" : "")

"The report: a table of the steps, then the detail of each step that has one."
function render(title, steps)
    v, _ = verdict(steps)
    io = IOBuffer()
    println(io, "# Gate — $title\n")
    bad = [s.name for s in steps if s.verdict in ("FAIL", "UNKNOWN")]
    println(io, "Verdict: $v", isempty(bad) ? "" : " — " * join(bad, ", "), "\n")
    println(io, "| step | verdict | numbers | time | log |\n|:--|:--|:--|--:|:--|")
    for s in steps
        println(io, "| $(s.name) | $(s.verdict) | $(s.numbers) | $(round(Int, s.secs)) s | $(isempty(s.log) ? "—" : "`$(s.log)`") |")
    end
    for s in steps
        isempty(s.detail) && continue
        println(io, "\n## $(s.name)\n")
        foreach(l -> println(io, "- ", l), s.detail)
    end
    return String(take!(io))
end

function main(args)
    usage = "usage: gate.jl <package> <out-dir> [--base <ref>] [--quick] [--named <list>]... [--units <unit>]... [--jobs <n>] [--no-sweep]"
    length(args) >= 2 || (println(stderr, usage); return 2)
    pkg, out = abspath(expanduser(args[1])), abspath(expanduser(args[2]))
    base, named, units, jobs, sweep, quick = "origin/main", String[], String[], 4, true, false
    rest = args[3:end]
    while !isempty(rest)
        a = popfirst!(rest)
        if a == "--no-sweep"
            sweep = false
        elseif a == "--quick"
            quick = true
        elseif a in ("--base", "--named", "--units", "--jobs") && !isempty(rest)
            v = popfirst!(rest)
            a == "--base" ? (base = v) : a == "--named" ? push!(named, abspath(expanduser(v))) :
            a == "--units" ? push!(units, v) : (jobs = something(tryparse(Int, v), 0))
        else
            println(stderr, usage)
            return 2
        end
    end
    jobs >= 1 || (println(stderr, "`--jobs` needs a whole number of workers, 1 or more."); return 2)
    !quick || isempty(named) || (println(stderr, "`--quick` runs no mutant, so it takes no `--named`."); return 2)
    isempty(units) || !isempty(named) || (println(stderr, "`--units` is for the lists of `--named`."); return 2)
    # mutate.jl reads a unit that starts with `--` as an option, and run-tests.jl a first unit
    # `list`, `select` or `affected` as a mode
    for u in units
        startswith(u, "--") || u in ("list", "select", "affected") || continue
        println(stderr, "`--units $u` names no unit: give a test file, a group or a label.")
        return 2
    end
    for l in named
        isfile(l) || (println(stderr, "$l does not exist"); return 2)
    end
    mkpath(out)
    # an interrupt does not reach the process group of a boxed ast-grep, so the exit ends it
    atexit(() -> foreach(group -> Hook.signal_group(group, Base.SIGKILL), Hook.BOXED))
    head = strip(read(`git -C $pkg rev-parse --short HEAD`, String))
    # git lists the paths of a range from the repository's root, and a package can lie below it
    root = readchomp(`git -C $pkg rev-parse --show-toplevel`)
    prefix = readchomp(`git -C $pkg rev-parse --show-prefix`)
    d = cd(() -> Check.range_diff(base, "HEAD"), root)
    pairs = cd(() -> Check.changed(d), root)
    pairs === nothing && (println(stderr, "git gives no diff of $base...HEAD in $pkg."); return 2)
    files = range_jl(pairs)
    steps = Step[]
    for name in step_names(quick)
        log = joinpath(out, "$name.log")
        if name == "static"
            push!(steps, cd(() -> run_static(d, files, log), root))
        elseif name == "format"
            push!(steps, format_step(root, files))
        elseif name == "dispatch"
            push!(steps, dispatch_step(logged(julia_cmd("dispatch-delta.jl", pkg, base), log)..., log))
        elseif name == "doctests"
            paths = [chopprefix(p, prefix) for (_, p) in pairs if startswith(p, prefix)]
            push!(steps, doctests_step(pkg, paths, () -> logged(julia_cmd("run-tests.jl", pkg, "doctests"), log), log))
        elseif name == "tests"
            push!(steps, tests_step(logged(julia_cmd("run-tests.jl", pkg, "affected"), log)..., log))
        elseif name == "named"
            for (k, l) in enumerate(named)
                list = joinpath(out, "named-$k.toml")
                cp(l, list; force = true)
                log = joinpath(out, "named-$k.log")
                u, why = named_units(pkg, list, units)
                s = named_step(logged(named_cmd(pkg, list, u), log)..., log)
                push!(steps, Step("named $(basename(l))", s.verdict, s.numbers * "; " * units_text(u), [why; s.detail],
                    s.secs, s.log))
            end
        elseif sweep
            list = joinpath(out, "generated.toml")
            log1 = joinpath(out, "mutants.log")
            code, _, t1 = logged(julia_cmd("mutants.jl", pkg, list, base), log1)
            if code == 0
                code, o, t2 = logged(julia_cmd("mutate.jl", pkg, "--warm", list, "--jobs", string(jobs)), log)
                push!(steps, generated_step(code, o, t1 + t2, log))
            else
                push!(steps, Step("generated", "UNKNOWN", "mutants.jl exited $code", String[], t1, log1))
            end
        end
    end
    report = joinpath(out, "gate.md")
    write(report, render(title(pkg, head, base, quick), steps))
    v, status = verdict(steps)
    println("Gate: $v — $report")
    return status
end

if abspath(PROGRAM_FILE) == @__FILE__
    exit(main(ARGS))
end
