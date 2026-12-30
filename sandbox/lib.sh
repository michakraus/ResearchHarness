#!/bin/sh
# Shared POSIX shell helpers for sandbox/agentbox and sandbox/claudex, installed at
# ~/.config/research-harness/sandbox/lib.sh. Sourcing this file assigns no shell variable outside
# subshells so callers' environments reach the launched frontend unchanged.

# refuse_as <prog> <message>: print `<prog>: <message>` on stderr and exit 2.
refuse_as() {
    printf '%s: %s\n' "$1" "$2" >&2
    exit 2
}

# resolve <program>: print what `command -v <program>` gives on the caller's PATH without the
# entries that match */cmux-cli-shims/* or */cmux-cli-shims. Run it in a command substitution: it
# assigns PATH and its own variables, which then stay in the subshell.
resolve() {
    found=
    rest=$PATH:
    while [ -n "$rest" ]; do
        entry=${rest%%:*}
        rest=${rest#*:}
        case $entry in
        */cmux-cli-shims/* | */cmux-cli-shims) ;;
        *) found=$found:$entry ;;
        esac
    done
    PATH=${found#:}
    command -v "$1"
}

# absolute <program> <path>: refuse unless <path>, what resolve gives for <program>, is absolute.
# Calls the sourcing launcher's `refuse`.
absolute() {
    case $2 in
    /*) ;;
    "") refuse "no program $1 on the PATH without the cmux-cli-shims entries" ;;
    *) refuse "$1 is $2 on the PATH, not an absolute path: a function, an alias or a relative PATH entry" ;;
    esac
}

# reject_settings <message> [args...]: refuse with <message> when any argument is --settings or
# starts with --settings=. Runs in a subshell so its variables never leak into the caller's shell.
reject_settings() {
    (
        msg=$1
        shift
        for arg in "$@"; do
            case $arg in
            --settings | --settings=*) refuse "$msg" ;;
            esac
        done
    ) || exit 2
}
