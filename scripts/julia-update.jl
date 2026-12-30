#!/usr/bin/env julia
#
# Keep the Julia installation, the default environments and the Kaimon MCP server current.
#
# Four steps, in this order, because each one depends on the one before:
#
# 1. `juliaup update`. It installs the newest release of every channel and deletes each release
#    that no channel names any more — including, possibly, the one this process and the Kaimon
#    server run from. A running process keeps working from a deleted release, but nothing new can
#    start from it. So every later step runs as a subprocess of the juliaup launcher, never of
#    `Sys.BINDIR`.
# 2. `Pkg.update()` in the default environment `@v#.#` of every `X.Y` channel. The channel
#    `release`, `nightly` and a pinned patch channel such as `1.12.6` are skipped: the first two
#    duplicate or have no stable environment, and a patch channel shares `@v1.12` with `1.12`.
#    Then `Pkg.update()` in the installed harness environment, when it exists.
# 3. `Pkg.Apps.update("Kaimon")`, and a check that Kaimon still loads under the server's load path.
#    An update reports a precompilation failure and still returns, so the load is the check.
# 4. The server check. If the Kaimon server runs from a Julia binary that no longer exists, it
#    cannot start a session and never recovers, so the job restarts it. That stops every live
#    session, which have lost nothing that a restart could keep. Any other reason for a restart —
#    a new Kaimon version, a changed Kaimon dependency in Manifest.toml, a new default release — is
#    reported and left to a person.
#
# The job runs on macOS under launchd and on Linux under `systemd --user`. On macOS one run does
# the four steps; the service manager, the restart, the notifier, the log and how the server's
# binary is read are in the branch on the system below. The tools are found on the PATH, which the
# job's plist or unit fixes to directories that no session can write.
#
# On Linux the script is the update phase, steps 1 to 3, which the unit's `ExecStart` runs under
# `bwrap`, where no other process, no service manager and no session bus is in sight. It writes
# its failures, the Kaimon versions before and after the update, any changed Kaimon dependencies,
# and the Sys.BINDIR of the default release into STATE, one `key=value` per line. The unit's
# `ExecStopPost` then runs `julia-update-server`, a POSIX `sh` script outside `bwrap`, which reads
# STATE as data, runs step 4 and sends the alerts; it runs no Julia, because the jobs write the
# depots and the releases. JULIA_UPDATE_SYSTEM, `Darwin` or `Linux`, takes the place of the
# system's own name, so that the cases of tests/harness/jobsandbox.py run the Linux phase on macOS.
#
# The app environment at ~/.julia/environments/apps/Kaimon is a derived artefact: every upgrade
# regenerates its Project.toml from Kaimon's own, so nothing added there survives. Tools reach
# JuliaFormatter and Aqua through a session, whose load path carries @v#.#.
#
# Every Kaimon update reinstalls the `kaimon` shim, and Pkg pins one absolute juliaup release
# inside it. The Kaimon LaunchAgent overrides that with JULIA_APPS_JULIA_CMD, so
# only a bare shim call reads it.
#
# A failure or a due restart also sends a desktop notification, because nobody reads the log.
#
# The script itself loads the standard library of its own release only: the load path is
# `@stdlib`, and the depot path keeps only the release's own depots, below `dirname(Sys.BINDIR)`.
# The jobs write `~/.julia`, so a package of the default environment `@v#.#` or of a depot there
# would otherwise run in the script's own process. Each step that runs Julia does so in a
# subprocess, which reads the load path and the depot path of its own environment.

empty!(LOAD_PATH)
push!(LOAD_PATH, "@stdlib")
filter!(d -> startswith(d, dirname(Sys.BINDIR) * '/'), DEPOT_PATH)

using Dates
using TOML

const JULIA = joinpath(homedir(), ".juliaup", "bin", "julia")
const JULIAUP = joinpath(homedir(), ".juliaup", "bin", "juliaup")
const JULIAUP_JSON = joinpath(homedir(), ".julia", "juliaup", "juliaup.json")
const APP = joinpath(homedir(), ".julia", "environments", "apps", "Kaimon")
# The harness's Julia environment, installed by `harness install --apply`.
const HARNESS_ENV = get(ENV, "RESEARCH_HARNESS_JULIA",
                        joinpath(homedir(), ".local", "share", "research-harness", "julia"))
const KAIMON_PORT = 2828
# The file of the update phase on Linux, which julia-update-server reads.
const STATE = joinpath(homedir(), ".cache", "julia-update", "state")
const SYSTEM = get(ENV, "JULIA_UPDATE_SYSTEM", string(Sys.KERNEL))

# The system's own parts of macOS, in this one branch: the service manager, the restart of the
# Kaimon server and the line that names it, the log, the notifier, and how the server's binary is
# read. On Linux julia-update-server holds them.
if SYSTEM == "Darwin"
    # The Kaimon job's label is `<launchd_prefix>.kaimon`, from the private profile, as in
    # launchagents/kaimon.plist.
    const PROFILE = get(ENV, "RESEARCH_HARNESS_PROFILE",
                        joinpath(homedir(), ".config", "research-harness", "profile.toml"))
    const KAIMON_JOB = TOML.parsefile(PROFILE)["launchd_prefix"] * ".kaimon"
    const SERVICE_MANAGER = "launchd"
    const RESTART_HINT = "launchctl kickstart -k gui/\$(id -u)/$KAIMON_JOB"
    const LOG = "~/Library/Logs/julia-update/"
    const NOTIFIER = "osascript"
    const MANAGER = "launchctl"
    restart_cmd(manager) = `$manager kickstart -k gui/$(Libc.getuid())/$KAIMON_JOB`
    notify_cmd(notifier, message) =
        `$notifier -e $("display notification \"$message\" with title \"julia-update\"")`
    """
    The binary of process `pid`, read with `lsof`: the first `n` line of `lsof -d txt -Fn`
    without its `n`, because `lsof` names the executable first and keeps its path after the file
    is deleted. `:ended` when `lsof` prints nothing, as for a process that has ended, and an
    `Unreadable` when `lsof` cannot start or lists no name. Not `ps`: the job's profile refuses
    the exec of the setuid `/bin/ps`. `-w` keeps `lsof`'s warnings out of the log.
    """
    function binary_of(lsof, pid)
        lines = output_lines(`$lsof -w -a -p $pid -d txt -Fn`)
        lines isa Unreadable && return lines
        isempty(lines) && return :ended
        name = findfirst(startswith('n'), lines)
        name === nothing && return Unreadable("lsof lists no binary of process $pid")
        return String(chop(lines[name]; head = 1, tail = 0))
    end
elseif SYSTEM != "Linux"
    error("julia-update.jl runs on macOS and Linux, not on $SYSTEM")
end

"""
Run `cmd` with its output in the log, and return whether it succeeded.

Pkg reports on `stderr`, so the subprocess's `stderr` joins `stdout` and the log reads in order.
Julia buffers `stdout` when launchd points it at a file, so each header is flushed before the
subprocess writes to the same file.
"""
function step(name, cmd)
    println("--- ", name)
    flush(stdout)
    ok = success(run(pipeline(ignorestatus(cmd); stderr = stdout); wait = true))
    ok || println("FAILED: ", name)
    return ok
end

"""
The `X.Y` channels juliaup has installed.

`juliaup.json` is JSON and Base has no JSON parser, so the channel names are matched as the keys
`"X.Y": {`. A release key is `"1.13.1+0.aarch64…"` and never ends its quote after `X.Y`.
"""
function minor_channels()
    json = read(JULIAUP_JSON, String)
    channels = unique(m[1] for m in eachmatch(r"\"(\d+\.\d+)\"\s*:\s*\{", json))
    return sort(channels; by = VersionNumber)
end

"""The installed Kaimon version, read from the app project."""
function kaimon_version()
    project = joinpath(APP, "Project.toml")
    isfile(project) || return nothing
    return get(TOML.parsefile(project), "version", nothing)
end

"""
The packages recorded in Kaimon's app manifest, excluding Kaimon itself, keyed by `(name, uuid)`
with value `(version, git-tree-sha1, path)`. Empty when no manifest exists.
"""
function kaimon_deps()
    manifest = joinpath(APP, "Manifest.toml")
    result = Dict{Tuple{String,String},Tuple{String,String,String}}()
    isfile(manifest) || return result
    deps = get(TOML.parsefile(manifest), "deps", nothing)
    deps isa AbstractDict || return result
    for (name, entries) in deps
        name == "Kaimon" && continue
        entries isa AbstractVector || continue
        for entry in entries
            entry isa AbstractDict || continue
            uuid = string(get(entry, "uuid", ""))
            ver = string(get(entry, "version", ""))
            sha = string(get(entry, "git-tree-sha1", ""))
            path = string(get(entry, "path", ""))
            result[(String(name), uuid)] = (ver, sha, path)
        end
    end
    return result
end

"""
Human-readable descriptions of every package that was added, removed or changed between two
`kaimon_deps()` snapshots, sorted by `(name, uuid)`.
"""
function dep_changes(before::AbstractDict, after::AbstractDict)
    changes = String[]
    for key in sort(collect(union(keys(before), keys(after))))
        name = key[1]
        old = get(before, key, nothing)
        new = get(after, key, nothing)
        old == new && continue
        if old === nothing
            v2 = new[1]
            push!(changes, isempty(v2) ? "+$name" : "+$name $v2")
        elseif new === nothing
            v1 = old[1]
            push!(changes, isempty(v1) ? "-$name" : "-$name $v1")
        elseif old[1] != new[1] && !isempty(old[1]) && !isempty(new[1])
            push!(changes, "$name $(old[1]) -> $(new[1])")
        else
            v2 = new[1]
            push!(changes, isempty(v2) ? "$name (updated)" : "$name $v2 (updated)")
        end
    end
    return changes
end

"""Join dependency change descriptions into one compact summary, capping at `limit` entries."""
function summarize_deps(changes::AbstractVector{<:AbstractString}; limit::Int = 5)
    length(changes) <= limit && return join(changes, ", ")
    return join(changes[1:limit], ", ") * " and $(length(changes) - limit) more"
end

"""
A failure to read the server: the `reason`, for the log. Never "no server".
"""
struct Unreadable
    reason::String
end

"""
The non-empty lines that `cmd` prints, whatever its exit status, or an `Unreadable` with the
error when `cmd` cannot start, as when a sandbox profile refuses its exec. Any other exception
propagates.
"""
function output_lines(cmd)
    out = try
        read(ignorestatus(cmd), String)
    catch e
        e isa Base.IOError || rethrow()
        return Unreadable(sprint(showerror, e))
    end
    return filter(!isempty, split(out, '\n'))
end

"""
The Julia binary of the process that listens on the Kaimon port: its path, `:none` when no
process listens, `:ended` when the process ended before its binary was read, `:nolsof` when no
`lsof` is on the PATH, or an `Unreadable` when `lsof` cannot start or lists no binary. A tool
that is missing or cannot read is never "no server".
"""
function server_julia()
    lsof = Sys.which("lsof")
    lsof === nothing && return :nolsof
    pids = output_lines(`$lsof -nP -iTCP:$KAIMON_PORT -sTCP:LISTEN -t`)
    pids isa Unreadable && return pids
    isempty(pids) && return :none
    return binary_of(lsof, first(pids))
end

"""The Sys.BINDIR of the release that the launcher resolves for the default channel."""
default_bindir() = readchomp(`$JULIA --startup-file=no -e 'print(Sys.BINDIR)'`)

"""The Julia binary that the launcher resolves for the default channel."""
default_julia() = joinpath(default_bindir(), "julia")

"""
Show a desktop notification, or only a log line when the notifier is not on the PATH.
`Base.notify` is a different function, hence the name.
"""
function alert(message)
    notifier = Sys.which(NOTIFIER)
    if notifier === nothing
        println("No $NOTIFIER on the PATH, so no notification: ", message)
    else
        run(ignorestatus(notify_cmd(notifier, message)))
    end
    return nothing
end

"""
Steps 1 to 3: the failures, the Kaimon versions before and after the update, and the dependency
changes in Kaimon's app manifest.
"""
function update_phase()
    failures = String[]

    step("juliaup update", `$JULIAUP update`) || push!(failures, "juliaup update")

    for channel in minor_channels()
        name = "Pkg.update() in @v$channel"
        cmd = `$JULIA +$channel --startup-file=no -e 'using Pkg; Pkg.update()'`
        step(name, cmd) || push!(failures, name)
    end

    # The installed copy of the harness environment, never the checkout's Project.toml: this job
    # runs outside the session sandbox, and a session can edit the checkout.
    if isfile(joinpath(HARNESS_ENV, "Project.toml"))
        name = "Pkg.update() in $HARNESS_ENV"
        cmd = `$JULIA --startup-file=no --project=$HARNESS_ENV -e 'using Pkg; Pkg.update()'`
        step(name, cmd) || push!(failures, name)
    end

    before = kaimon_version()
    before === nothing && error("no Kaimon app project at $APP")
    before_deps = kaimon_deps()
    update = `$JULIA --startup-file=no -e 'using Pkg; Pkg.Apps.update("Kaimon")'`
    step("Pkg.Apps.update(\"Kaimon\")", update) || push!(failures, "Kaimon update")
    after = kaimon_version()
    deps = dep_changes(before_deps, kaimon_deps())
    # Kaimon reads its config.json from KAIMON_CONFIG_DIR as it loads. The load check names an
    # empty directory there: the job's profile refuses ~/.config/kaimon, which holds the server's
    # keys, and Kaimon loads without a config.
    loads = `$JULIA --startup-file=no -e 'using Kaimon'`
    loaded = mktempdir() do config
        env = merge(ENV, Dict("JULIA_LOAD_PATH" => APP, "KAIMON_CONFIG_DIR" => config))
        return step("using Kaimon", setenv(loads, env))
    end
    if !loaded
        push!(failures, "Kaimon $after does not load; reinstall with Pkg.Apps.add(\"Kaimon\")")
    end
    return failures, before, string(after), deps
end

"""
Step 4 and the alerts, after the update phase's `failures`, the Kaimon versions `before` and
`after` it, and any dependency changes `deps`: 1 when a step failed, else 0.
"""
function server_phase(failures, before, after, deps = String[])
    failures = copy(failures)
    println("--- server check")
    server = server_julia()
    due = String[]
    if server isa Unreadable
        println("FAILED: cannot read the server: ", server.reason)
        push!(failures, "cannot read the server")
    elseif server === :nolsof
        println("FAILED: cannot read the server, because no lsof is on the PATH.")
        push!(failures, "cannot read the server")
    elseif server === :none
        println("No process listens on port $KAIMON_PORT; $SERVICE_MANAGER restarts the server.")
    elseif server === :ended
        println("The process on port $KAIMON_PORT ended before its binary was read; ",
                "$SERVICE_MANAGER restarts the server.")
    elseif !isfile(server)
        println("The server ran from $server, which juliaup deleted.")
        manager = Sys.which(MANAGER)
        if manager === nothing
            println("FAILED: cannot restart the server, because no $MANAGER is on the PATH.")
            push!(failures, "restart of the server")
        elseif step("restart the server", restart_cmd(manager))
            println("RESTARTED: the server.")
        else
            push!(failures, "restart of the server")
        end
    else
        before == after || push!(due, "Kaimon $before -> $after; the server runs $before")
        isempty(deps) || push!(due, "Kaimon dependencies changed ($(summarize_deps(deps)))")
        server == default_julia() || push!(due, "the server runs $server, not the default release")
    end

    if isempty(due)
        println("Kaimon $after. No restart due.")
    else
        println("RESTART DUE: ", join(due, "; "), ". ",
            "Run: $RESTART_HINT — it stops every live session. ",
            "A new Kaimon version can advertise tools that ~/Research/.kaimon/tools.json has ",
            "never seen, so read the tool list after the restart.")
        alert("Kaimon restart due")
    end

    if !isempty(failures)
        println("FAILED: ", join(failures, "; "))
        alert("$(length(failures)) step(s) failed; see $LOG")
        return 1
    end
    return 0
end

"`value` as one line of STATE, each line break a space: julia-update-server reads a value per line."
one_line(value) = replace(string(value), r"[\r\n]" => " ")

"""
The update phase on Linux: STATE of an earlier run removed first, so that a run that ends in an
error leaves none, then steps 1 to 3, then STATE written whole, through a new file that is then
renamed, with `before`, `after`, `bindir`, an optional `deps` summary when Kaimon's manifest
dependencies changed, and a `failure` per failed step. A launcher that does not print the default
release's Sys.BINDIR gives an empty `bindir` and a failure of its own. 1 when a step failed, else 0.
"""
function update_only()
    rm(STATE; force = true)
    failures, before, after, deps = update_phase()
    bindir = try
        default_bindir()
    catch e
        e isa ProcessFailedException || rethrow()
        push!(failures, "the Sys.BINDIR of the default release, which $JULIA did not print")
        ""
    end
    lines = ["before=$(one_line(before))", "after=$(one_line(after))", "bindir=$(one_line(bindir))"]
    isempty(deps) || push!(lines, "deps=$(one_line(summarize_deps(deps)))")
    append!(lines, ("failure=$(one_line(f))" for f in failures))
    mkpath(dirname(STATE))
    write(STATE * ".new", join(lines, "\n") * "\n")
    mv(STATE * ".new", STATE; force = true)
    isempty(failures) || println("FAILED: ", join(failures, "; "))
    return isempty(failures) ? 0 : 1
end

function main()
    println("=== julia-update ", Dates.format(now(), "yyyy-mm-dd HH:MM:SS"), " ===")
    return SYSTEM == "Linux" ? update_only() : server_phase(update_phase()...)
end

exit(main())
