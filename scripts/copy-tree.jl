# Copy a package's directory into a new or empty directory, without the files that a copy must not
# hold:
#
#   julia --startup-file=no copy-tree.jl <package> <dest>
#
# The copy is Julia's own `readdir` and `cp`, with no external program: in some sandboxes rsync
# cannot enter its destination under ~/Research/.scratch (`change_dir#1 … Operation not
# permitted`), even after a `cd` into it, while `cp` writes there.
#
# The copy leaves out each entry whose name matches a pattern of `LEFT_OUT`, at any depth, and in
# any case of its letters. `.git` holds no file that a run needs. `.claude/` holds the
# harness-made `.cc-writes`, whose `mkdir` the sandbox refuses in a copy, and the sandbox denies
# every write to a `.githooks` under ~/Research. The sandbox denies the read of each name of its
# `Read(**/…)` entries in any case of its letters: `.env`, `.env.*`, `secrets`, `*.pem`, `*.key`,
# `id_rsa*` and `id_ed25519*`, such as the `.pem` certificates below `docs/.CondaPkg/`. The names
# are matched before any `stat`, so the copy never reads such a file. A symbolic link is copied as
# a link.

# Each pattern matches a whole name; `*` matches any run of characters.
const LEFT_OUT = [".git", ".claude", ".githooks", ".env", ".env.*", "secrets", "*.pem", "*.key",
    "id_rsa*", "id_ed25519*"]

const LEFT_OUT_REGEX = Regex("^(?:" * join((join(("\\Q$s\\E" for s in split(p, '*')), ".*")
                                            for p in LEFT_OUT), "|") * ")\$", "i")

"Whether a copy leaves out an entry of the name `name`, at any depth."
left_out(name) = occursin(LEFT_OUT_REGEX, name)

"""
Copy the directory `pkg` into the new or empty directory `copy`, without each entry that
`left_out` names and without the paths `leave_out`, relative to `pkg`. Return `copy`.
"""
function copy_tree(pkg, copy, leave_out = String[])
    isdir(copy) && !isempty(readdir(copy)) && error("$copy is not empty")
    skip = Set(normpath.(leave_out))
    function walk(rel)
        mkpath(joinpath(copy, rel))
        for name in readdir(joinpath(pkg, rel))
            r = joinpath(rel, name)
            (left_out(name) || r in skip) && continue
            src = joinpath(pkg, r)
            # a link is copied without a `stat` of its target, which `cp` makes
            if islink(src)
                symlink(readlink(src), joinpath(copy, r))
            elseif isdir(src)
                walk(r)
            else
                cp(src, joinpath(copy, r))
            end
        end
    end
    walk("")
    return copy
end

function main(args)
    length(args) == 2 || (println(stderr, "usage: copy-tree.jl <package> <dest>"); return 2)
    pkg, dest = abspath(expanduser(args[1])), abspath(expanduser(args[2]))
    copy_tree(pkg, dest)
    println("$dest: a copy of $pkg")
    return 0
end

if abspath(PROGRAM_FILE) == @__FILE__
    exit(main(ARGS))
end
