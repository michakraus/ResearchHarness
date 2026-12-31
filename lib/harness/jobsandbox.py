"""The Seatbelt profiles of the launch agents `kaimon` and `julia-update` on macOS, and the
arguments of `bwrap` for their `systemd --user` units on Linux.

    harness render sandbox/kaimon.sb           # print the profile of the Kaimon server
    harness render sandbox/julia-update.sb     # print the profile of the update job
    harness render sandbox/kaimon.bwrap        # print the bwrap arguments of the Kaimon server
    harness render sandbox/julia-update.bwrap  # print the bwrap arguments of the update job
    harness test jobsandbox                    # the cases in tests/harness/jobsandbox.py

`sandbox/daemon.toml` holds the rules of both jobs. `load` reads it into a `DaemonPolicy`, a frozen
dataclass: once for both jobs the denied operations and the denied Mach services, on Linux the
system paths that both read (`linux_read`) and the root entries that are a link on one Linux and a
directory on another (`linux_links`), and for each job of JOBS, in a table `[job.<name>]`, its read
paths, read files, write paths, write files, write denies, write-denied files (`deny_write_files`),
the files that it writes back inside a write deny, the directories that it writes on Linux only
(`linux_write`), the paths below which it connects to a Unix socket (`unix_sockets`), `pty`, whether
it uses pseudo-terminals, and `network`, one of NETWORKS (`JobRules`). Each key is required, `pty`
is true or false, `network` is the string "open" or "loopback", and a job with "open" has no
`unix_sockets`, because it reaches every socket. Each other value is a list of strings, and a path
is a token of TOKENS alone, or a start, `~`, nothing or a token, and then `/` and one or more
segments, none of them empty, `.` or `..`, so no `//` and no final `/`; a read file can also be the
root `/` alone, which dyld reads when a process starts. A `linux_write` path starts with `~/`. A
path of `linux_read` and `linux_links` is `/` and one or more such segments, and one of
`linux_links` has one segment only.
A system path is in its real form: a path at or below `/etc`, `/tmp` or `/var`, in any case of
letters, is refused, because Seatbelt matches a path after it resolves the symlink
`/etc -> private/etc`, and a file system that ignores case reads `/ETC` as `/etc`. A denied
operation is lower-case words joined by `-`, with `*` (OPERATION), because the renderer writes it
into the profile as it is. A file that is not UTF-8 or not TOML, a missing job or key, an unknown
key or job, a relative path, a path with such a segment, a path in its link form, another operation,
a `pty` that is not a boolean, a `network` that is not one of NETWORKS, a socket path of a job with
"open" and another value that is not a list of strings raise HarnessError, which names the key or
the path.

`profile` renders the profile of one job as SBPL text, in this order: `(version 1)`,
`(allow default)`, `(deny file-read* file-write*)`, `(allow file-read-metadata)`, one
`(allow file-read* …)` with a `subpath` per read path and a `literal` per read file, one
`(allow file-write* …)` with a `subpath` per write path and a `literal` per write file, for a job
with `pty = true` `(allow pseudo-tty)` and one `(allow file-read* file-write* file-ioctl …)` with
the `literal` PTY_MASTER and the `regex` PTY_SLAVES, both fixed in this module, one
`(deny file-write* …)` with a `subpath` per write deny, a `literal` per write-denied file, a
`regex` per repository part of REPOSITORY_PARTS at any depth below ~/Research and one exact-path
regex for the .git entry, one `(allow file-write* …)` with a `literal` per file written back, a
deny of directory unlink at and below ~/Research, one `(deny <operation>)` per denied operation,
and one `(deny mach-lookup …)` with a `global-name` per denied service; and last, for a job with
`network = "loopback"`, the three rules of `network_rules`: `(deny network-outbound)`,
`(allow network-outbound (remote ip "localhost:*"))`, which allows a connect to 127.0.0.1 and
::1, and one `(allow network-outbound …)` with a `(remote unix-socket (subpath …))` per socket
path, the forms of srt. A job with "open" gets no rule of the network. Seatbelt applies the last
rule that matches, so the write denies follow the write allows, the files written back follow the
write denies, and the network allows follow the network deny and every other rule. A block whose
list is empty is left out, because a block with no filter matches every path, or every connect.
`~` becomes `home`, `$HARNESS` the profile's `harness`, and each `getconf` token its value
(`UserDirs`) without a final `/`, with a leading `/var/` written as `/private/var/`, in a socket
path as in a file rule. Every path and regex is an ordinary SBPL string, with `"` and `\\` escaped,
and a regex escapes the metacharacters of the home path.
`profile` reads no Linux key.

`bwrap_args` gives the static arguments of `bwrap` for one job, in this order: BWRAP_START, which
makes new namespaces of every kind but the network, ends the job with its unit, and mounts a new
/proc, a private /dev and devpts, /sys read-only and a new /tmp; `--ro-bind-try` of each path of
`linux_read`; for each entry of `linux_links` as the host has it (`LinuxRoot`, `linux_root`)
`--symlink` of its target for a link and `--ro-bind` for a directory; `--tmpfs` of the home; then
`--ro-bind-try` of each read path and read file, `--bind-try` of each write path, write file and
`linux_write` path with `--bind` of each pin (`pins`) among them (`writable`), `--ro-bind` of
each directory write deny, `--ro-bind-try` of each file write deny (`deny_write_files`),
`--bind-try` of each file written back, and for Kaimon optional device binds of individual GPU
nodes present at render time. Of the job's lists it takes only a `~/` path, `~` becoming `home`,
and `$HARNESS` and a path below it, `$HARNESS` becoming the profile's `harness`: an absolute path,
the root `/`, the `$DARWIN` tokens, MACOS_LIBRARY and every path below it are macOS's, and `pty`,
`network` and `unix_sockets` give no argument, so the job keeps the network. A directory write
deny at or below a visible directory gets a mandatory read-only bind (`--ro-bind`); a file write
deny (`deny_write_files`) at or below a visible directory gets `--ro-bind-try` so a missing file
does not block job startup and `linux_dirs` never creates a directory at its path.
A writable grant at or below a write deny is bound read-only at the grant itself, including
file grants, so no additional host paths are exposed. A pin is a path from a
write path of the job down to a bind source of the other job of JOBS, its pins included, which is
no effective mount point of the job yet (a bind destination that no later bind covers): bound onto
itself it is a mount point in the job's namespace, which the job cannot rename or remove while the
other job's `bwrap` mounts it, and a pin below a write deny of the job raises HarnessError. The
pins of the two jobs are computed against each other until no new pin appears, and each pin is
bound after the last write bind at or above it and before the first one after that below it, so
that no later bind covers it. `linux_dirs` names the directory write denies that are left in, the
`linux_write` paths and the pins that are directories, and `linux_files` the pins that are files,
which must exist before the job starts; `deny_write_files` entries belong to neither. An argument
that holds a newline raises HarnessError, because `jobbox` reads one argument per line.

`harness render` of a template `sandbox/<job>.sb` or `sandbox/<job>.bwrap` (`job_of`), a file
that does not exist, prints `render` of that job; a `.bwrap` template prints `bwrap_args` with the
profile's `home` and `harness` and `linux_root` of this host, one argument per line, and a `.sb`
template prints `profile` with the rule list `daemon.toml` beside the template, the profile's
`home` and `harness`, and the values of `getconf DARWIN_USER_TEMP_DIR` and
`getconf DARWIN_USER_CACHE_DIR`. A `getconf` that is not on the PATH, fails, or prints other than
one absolute path, a rule list that `load` refuses, a job that is not one of JOBS, and a `bwrap`
argument with a newline, end it with exit 2 and one line. `harness setup` on macOS and the
services script of the dotfiles kit write each `.sb` render into
`~/.config/research-harness/sandbox/<job>.sb` before they render and load the job's plist, and
before kaimon's profile they install PS_SHIM into SHIMS, which kaimon's profile reads and its plist
puts first on the job's PATH: the exec of the setuid /bin/ps fails under a Seatbelt profile, and
Kaimon reads a failed `ps -o state= -p PID` as a dead session. On Linux both, after the sandbox
check of `harness doctor`, install JOBBOX and UPDATE_SERVER into ~/.local/bin, write each
`.bwrap` render into `~/.config/research-harness/sandbox/<job>.bwrap` and create the directories
of `linux_dirs` and the files of `linux_files` before they render the units, which start each
job's program through `jobbox`, and julia-update's unit runs UPDATE_SERVER after it.

On Linux, `jobbox` also pins writable ancestors of static write denies and of Git paths found
at startup, before applying their read-only binds.

The module has no subcommand; its cases live in `tests/harness/jobsandbox.py`.
"""

import dataclasses
import pathlib
import re
import shutil
import subprocess
import tomllib
from collections.abc import Sequence
from typing import cast

from . import REPO, HarnessError

POLICY = REPO / "sandbox" / "daemon.toml"
JOBBOX = REPO / "sandbox" / "jobbox"
UPDATE_SERVER = REPO / "scripts" / "julia-update-server"
JOBS = ("kaimon", "julia-update")
# The path-list keys of a job's table, its boolean key, its network key and the values of that key,
# and the keys of the rule list's top level.
JOB_KEYS = (
    "read",
    "read_files",
    "write",
    "write_files",
    "deny_write",
    "deny_write_files",
    "allow_write_files",
    "linux_write",
    "unix_sockets",
)
PTY_KEY = "pty"
NETWORK_KEY = "network"
NETWORKS = ("open", "loopback")
TOP_KEYS = ("deny_operations", "deny_services", "linux_read", "linux_links", "job")
TOKENS = ("$DARWIN_USER_TEMP_DIR", "$DARWIN_USER_CACHE_DIR", "$HARNESS")
# The first arguments of `bwrap` for every job: new namespaces of every kind but the network, the
# end of the job with its unit, a new /proc and /dev, /sys read-only, and a new tmpfs
# at JOB_TMP, the job's own /tmp, which hides the sockets and files of the host's /tmp.
JOB_TMP = "/tmp"  # noqa: S108 -- the mount point of the job's own tmpfs, not a file in the host's /tmp
BWRAP_START = (
    "--unshare-all",
    "--share-net",
    "--die-with-parent",
    "--proc",
    "/proc",
    "--dev",
    "/dev",
    "--ro-bind",
    "/sys",
    "/sys",
    "--tmpfs",
    JOB_TMP,
)
# The per-user library of macOS, which a rule path names for the logs of a launch agent: on Linux
# it and every path below it are left out.
MACOS_LIBRARY = "~/Library"
# The directories at the root of macOS that are symlinks into /private: a rule names the real path.
LINKS = ("etc", "tmp", "var")
# A denied operation of SBPL: lower-case words joined by `-`, with `*` for a family.
OPERATION = re.compile(r"[a-z][a-z*-]*")
# The parts of a repository that no job writes, at any depth below ~/Research: the hooks and the
# configuration of git, which name programs that the next git command runs, and a tracked hook
# directory.
REPOSITORY_PARTS = (".git/hooks", ".git/config", ".githooks")
# The pseudo-terminal devices of macOS that a job with `pty = true` opens: the master multiplexer,
# and a regex for every slave, `/dev/ttys` and a number. Both are fixed here, never read from the
# rule list.
PTY_MASTER = "/dev/ptmx"
PTY_SLAVES = "^/dev/ttys[0-9]+$"
# The metacharacters of a POSIX extended regex.
REGEX_META = re.compile(r"([\\.\[\]()*+?{}|^$])")
# The directory that kaimon's plist puts first on the job's PATH, as a rule path, and the one
# program that `harness setup` installs there from the repository: a `ps` that answers Kaimon's
# liveness check of a session with `kill -0`, because the setuid /bin/ps does not start under a
# Seatbelt profile.
SHIMS = "~/.config/research-harness/sandbox/shims"
PS_SHIM = REPO / "sandbox" / "shims" / "ps"
# Seconds for one `getconf`.
TIMEOUT = 60


@dataclasses.dataclass(frozen=True, slots=True)
class JobRules:
    """The file rules of one job, each path as `daemon.toml` writes it, the paths below which it
    connects to a Unix socket, whether it uses pseudo-terminals, and its network, one of
    NETWORKS."""

    read: tuple[str, ...]
    read_files: tuple[str, ...]
    write: tuple[str, ...]
    write_files: tuple[str, ...]
    deny_write: tuple[str, ...]
    deny_write_files: tuple[str, ...]
    allow_write_files: tuple[str, ...]
    linux_write: tuple[str, ...]
    unix_sockets: tuple[str, ...]
    pty: bool
    network: str


@dataclasses.dataclass(frozen=True, slots=True)
class DaemonPolicy:
    """The rule list of `daemon.toml`: the rules of each job of JOBS, the operations and Mach
    services that both deny, and on Linux the system paths that both read and the root entries
    that are a link on one Linux and a directory on another."""

    kaimon: JobRules
    julia_update: JobRules
    deny_operations: tuple[str, ...]
    deny_services: tuple[str, ...]
    linux_read: tuple[str, ...]
    linux_links: tuple[str, ...]

    def rules(self, job: str) -> JobRules:
        """The rules of `job`; HarnessError for a job that is not one of JOBS."""
        if job == "kaimon":
            return self.kaimon
        if job == "julia-update":
            return self.julia_update
        raise HarnessError(f"no job {job!r}; the jobs are {', '.join(JOBS)}")


@dataclasses.dataclass(frozen=True, slots=True)
class UserDirs:
    """The per-user directories of macOS, as `getconf DARWIN_USER_TEMP_DIR` and
    `getconf DARWIN_USER_CACHE_DIR` print them."""

    temp: str
    cache: str


@dataclasses.dataclass(frozen=True, slots=True)
class LinuxRoot:
    """The host's entries of `linux_links`: `(path, target)` for each that is a symbolic link, and
    the path of each that is a directory."""

    links: tuple[tuple[str, str], ...]
    dirs: tuple[str, ...]


def strings(value: object, key: str, path: pathlib.Path) -> tuple[str, ...]:
    """`value` as a tuple, when it is a list of strings."""
    if not isinstance(value, list) or not all(isinstance(v, str) for v in cast("list[object]", value)):
        raise HarnessError(f"{path}: `{key}` is not a list of strings")
    return tuple(cast("list[str]", value))


def checked_path(p: str, key: str, path: pathlib.Path) -> str:
    """`p`, when it is a start, `~`, nothing or a token of TOKENS, and then a remainder: `""` after
    a token, else `/` and one or more segments, none of them empty, `.` or `..`; and no link form
    of LINKS, in any case of letters. The root `/` alone is also a path of a `read_files` key,
    because dyld reads the root directory when a process starts."""
    if p == "/" and key.endswith(".read_files"):
        return p
    start = next((t for t in TOKENS if p.startswith(t)), "~" if p.startswith("~") else "")
    rest = p[len(start) :]
    if not (start in TOKENS and rest == "") and not (
        rest.startswith("/") and all(s not in {"", ".", ".."} for s in rest[1:].split("/"))
    ):
        raise HarnessError(
            f"{path}: `{key}` holds {p!r}, which is neither a token alone nor ~, nothing or one of "
            f"{', '.join(TOKENS)} and then / and segments, none of them empty, `.` or `..`"
        )
    if p.startswith("/") and pathlib.PurePosixPath(p).parts[1].lower() in LINKS:
        head, sep, tail = p[1:].partition("/")
        raise HarnessError(
            f"{path}: `{key}` holds {p!r}, not its real form /private/{head.lower()}{sep}{tail}"
        )
    return p


def operations(value: object, path: pathlib.Path) -> tuple[str, ...]:
    """The denied operations, when each is an operation name of OPERATION."""
    names = strings(value, "deny_operations", path)
    for name in names:
        if OPERATION.fullmatch(name) is None:
            raise HarnessError(f"{path}: `deny_operations` holds {name!r}, which is no operation of SBPL")
    return names


def job_rules(table: object, job: str, path: pathlib.Path) -> JobRules:
    """The rules of the table `[job.<job>]`."""
    if not isinstance(table, dict):
        raise HarnessError(f"{path}: `job.{job}` is not a table")
    entries = cast("dict[str, object]", table)
    for key in entries:
        if key not in (*JOB_KEYS, PTY_KEY, NETWORK_KEY):
            raise HarnessError(f"{path}: unknown key `job.{job}.{key}`")
    lists: dict[str, tuple[str, ...]] = {}
    for key in JOB_KEYS:
        where = f"job.{job}.{key}"
        if key not in entries:
            raise HarnessError(f"{path}: no key `{where}`")
        lists[key] = tuple(checked_path(p, where, path) for p in strings(entries[key], where, path))
    for p in lists["linux_write"]:
        if not p.startswith("~/"):
            raise HarnessError(f"{path}: `job.{job}.linux_write` holds {p!r}, which is not a path below ~/")
    if PTY_KEY not in entries:
        raise HarnessError(f"{path}: no key `job.{job}.{PTY_KEY}`")
    pty = entries[PTY_KEY]
    if not isinstance(pty, bool):
        raise HarnessError(f"{path}: `job.{job}.{PTY_KEY}` is not true or false")
    if NETWORK_KEY not in entries:
        raise HarnessError(f"{path}: no key `job.{job}.{NETWORK_KEY}`")
    network = entries[NETWORK_KEY]
    if not isinstance(network, str) or network not in NETWORKS:
        raise HarnessError(
            f"{path}: `job.{job}.{NETWORK_KEY}` is {network!r}, not one of {', '.join(map(repr, NETWORKS))}"
        )
    if network == "open" and lists["unix_sockets"]:
        raise HarnessError(
            f"{path}: `job.{job}.unix_sockets` holds {list(lists['unix_sockets'])}, but the job's "
            f"network is 'open', which reaches every socket"
        )
    return JobRules(**lists, pty=pty, network=network)


def linux_paths(value: object, key: str, path: pathlib.Path) -> tuple[str, ...]:
    """The system paths of the top-level key `key`, when each is `/` and one or more segments,
    none of them empty, `.` or `..`, and, in `linux_links`, a single segment."""
    paths = strings(value, key, path)
    for p in paths:
        segments = p[1:].split("/")
        if not p.startswith("/") or any(s in {"", ".", ".."} for s in segments):
            raise HarnessError(
                f"{path}: `{key}` holds {p!r}, which is not / and segments, none of them empty, `.` or `..`"
            )
        if key == "linux_links" and len(segments) > 1:
            raise HarnessError(f"{path}: `{key}` holds {p!r}, which is not an entry of the root /")
    return paths


def load(path: pathlib.Path) -> DaemonPolicy:
    """The rule list at `path`, checked as the module docstring says."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise HarnessError(f"cannot read {path}: {e.strerror}") from None
    except UnicodeDecodeError as e:
        raise HarnessError(f"{path}: not UTF-8 at byte {e.start}") from None
    except tomllib.TOMLDecodeError as e:
        raise HarnessError(f"{path}: {e}") from None
    for key in TOP_KEYS:
        if key not in data:
            raise HarnessError(f"{path}: no key `{key}`")
    linux_read = linux_paths(data["linux_read"], "linux_read", path)
    linux_links = linux_paths(data["linux_links"], "linux_links", path)
    for key in data:
        if key not in TOP_KEYS:
            raise HarnessError(f"{path}: unknown key `{key}`")
    jobs = data["job"]
    if not isinstance(jobs, dict):
        raise HarnessError(f"{path}: `job` is not a table")
    tables = cast("dict[str, object]", jobs)
    for job in tables:
        if job not in JOBS:
            raise HarnessError(f"{path}: unknown key `job.{job}`")
    for job in JOBS:
        if job not in tables:
            raise HarnessError(f"{path}: no table `[job.{job}]`")
    return DaemonPolicy(
        kaimon=job_rules(tables["kaimon"], "kaimon", path),
        julia_update=job_rules(tables["julia-update"], "julia-update", path),
        deny_operations=operations(data["deny_operations"], path),
        deny_services=strings(data["deny_services"], "deny_services", path),
        linux_read=linux_read,
        linux_links=linux_links,
    )


def system_dir(value: str) -> str:
    """A `getconf` directory as a rule names it: no final `/`, and `/var/` as `/private/var/`."""
    value = value.rstrip("/")
    return "/private" + value if value.startswith("/var/") else value


def quoted(text: str) -> str:
    """`text` as an SBPL string: in double quotes, with `\\` and `"` escaped."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def regex_of(text: str) -> str:
    """The regex that matches `text` literally: each metacharacter of REGEX_META escaped."""
    return REGEX_META.sub(r"\\\1", text)


def part_regex(research: pathlib.Path, part: str, *, descendants: bool = True) -> str:
    """Match `part` at any depth below `research`, optionally including its descendants."""
    tail = "(/|$)" if descendants else "$"
    pattern = f"^{regex_of(str(research) + '/')}(.+/)?{regex_of(part)}{tail}"
    return f"(regex {quoted(pattern)})"


def block(head: str, filters: list[str]) -> list[str]:
    """The lines of the rule `(head filter …)`, one filter per line; none for no filter."""
    if not filters:
        return []
    return [f"({head}", *(f"    {f}" for f in filters[:-1]), f"    {filters[-1]})"]


def pty_rules() -> list[str]:
    """The lines of the two rules that let a job use pseudo-terminals, as Apple's own profiles
    write them: the operation `pseudo-tty`, and reads, writes and ioctls of PTY_MASTER and of every
    slave of PTY_SLAVES."""
    filters = [f"(literal {quoted(PTY_MASTER)})", f"(regex {quoted(PTY_SLAVES)})"]
    return ["(allow pseudo-tty)", *block("allow file-read* file-write* file-ioctl", filters)]


def network_rules(sockets: list[str]) -> list[str]:
    """The lines of the three rules of a job with `network = "loopback"`, as srt writes them: the
    deny of all outbound traffic, the allow of the loopback addresses, and one allow with a filter
    of `sockets` per socket path, left out for none."""
    return [
        "(deny network-outbound)",
        '(allow network-outbound (remote ip "localhost:*"))',
        *block("allow network-outbound", sockets),
    ]


def profile(
    policy: DaemonPolicy, job: str, home: pathlib.Path, dirs: UserDirs, harness: pathlib.Path | None = None
) -> str:
    """The SBPL profile of `job`, as the module docstring says. `dirs` holds the values of the two
    `getconf` tokens, and `harness` is the profile's `harness`, `home/Research/Harness` without it."""
    rules = policy.rules(job)
    values = {
        "$DARWIN_USER_TEMP_DIR": system_dir(dirs.temp),
        "$DARWIN_USER_CACHE_DIR": system_dir(dirs.cache),
        "$HARNESS": str(harness if harness is not None else home / "Research" / "Harness"),
    }

    def real(p: str) -> str:
        if p.startswith("~/"):
            return str(home / p[2:])
        for token, value in values.items():
            if p == token or p.startswith(token + "/"):
                return value + p[len(token) :]
        return p

    def filters(paths: tuple[str, ...], files: tuple[str, ...]) -> list[str]:
        return [f"(subpath {quoted(real(p))})" for p in paths] + [
            f"(literal {quoted(real(p))})" for p in files
        ]

    research = home / "Research"
    lines = [
        f"; The Seatbelt profile of the job {job}, from sandbox/daemon.toml.",
        "(version 1)",
        "(allow default)",
        "(deny file-read* file-write*)",
        "(allow file-read-metadata)",
        *block("allow file-read*", filters(rules.read, rules.read_files)),
        *block("allow file-write*", filters(rules.write, rules.write_files)),
        *(pty_rules() if rules.pty else []),
        *block(
            "deny file-write*",
            filters(rules.deny_write, rules.deny_write_files)
            + [part_regex(research, p) for p in REPOSITORY_PARTS]
            + [part_regex(research, ".git", descendants=False)],
        ),
        *block("allow file-write*", filters((), rules.allow_write_files)),
        # A path deny does not follow a relocated ancestor. Protect directories even for repositories
        # that appear after rendering; writable regular files can still be replaced atomically.
        "(deny file-write-unlink",
        f"    (require-all (subpath {quoted(str(research))}) (vnode-type DIRECTORY)))",
        *(f"(deny {operation})" for operation in policy.deny_operations),
        *block("deny mach-lookup", [f"(global-name {quoted(s)})" for s in policy.deny_services]),
        *(
            network_rules([f"(remote unix-socket (subpath {quoted(real(p))}))" for p in rules.unix_sockets])
            if rules.network == "loopback"
            else []
        ),
    ]
    return "\n".join(lines) + "\n"


def home_path(p: str, home: pathlib.Path, harness: pathlib.Path) -> pathlib.Path | None:
    """The rule path `p` on Linux: a `~/` path below `home`, `$HARNESS` and a path below it below
    `harness`, and None for every other path, which is macOS's, as is ~/Library and every path
    below it."""
    if p == MACOS_LIBRARY or p.startswith(MACOS_LIBRARY + "/"):
        return None
    if p.startswith("~/"):
        return home / p[2:]
    if p == "$HARNESS":
        return harness
    if p.startswith("$HARNESS/"):
        return harness / p[len("$HARNESS/") :]
    return None


def linux_lists(
    rules: JobRules, home: pathlib.Path, harness: pathlib.Path
) -> tuple[
    list[pathlib.Path],
    list[pathlib.Path],
    list[pathlib.Path],
    list[pathlib.Path],
    list[pathlib.Path],
]:
    """The Linux paths of a job, in the order of the binds: what it reads, what it writes, its
    directory write denies, its file write denies (`deny_write_files`), and the files it writes
    back inside them. A directory deny within a visible directory needs a mandatory bind so a
    missing source cannot be created through a writable parent; a file deny uses `--ro-bind-try`
    and is excluded from `linux_dirs` and `linux_files`. A grant wholly inside a deny only needs
    an optional read-only bind of the grant itself."""

    def linux(*keys: tuple[str, ...]) -> list[pathlib.Path]:
        return [q for ps in keys for p in ps if (q := home_path(p, home, harness)) is not None]

    reads = linux(rules.read, rules.read_files)
    writes = linux(rules.write, rules.write_files, rules.linux_write)
    seen = linux(rules.read, rules.write, rules.linux_write)
    denied_dirs = linux(rules.deny_write)
    denied_files = linux(rules.deny_write_files)
    denies = [d for d in denied_dirs if any(d.is_relative_to(v) for v in seen)]
    deny_files = [d for d in denied_files if any(d.is_relative_to(v) for v in seen)]
    writable_paths: list[pathlib.Path] = []
    for w in writes:
        if any(w.is_relative_to(d) for d in (*denied_dirs, *denied_files)):
            reads.append(w)
        else:
            writable_paths.append(w)
    return reads, writable_paths, denies, deny_files, linux(rules.allow_write_files)


def effective(paths: Sequence[pathlib.Path]) -> set[pathlib.Path]:
    """The effective mount points of binds with the destinations `paths`, in their order: each
    destination that no later bind covers at a strict ancestor."""
    return {p for i, p in enumerate(paths) if not any(p != q and p.is_relative_to(q) for q in paths[i + 1 :])}


def job_pins(
    policy: DaemonPolicy,
    job: str,
    home: pathlib.Path,
    harness: pathlib.Path,
    theirs: Sequence[tuple[pathlib.Path, bool]],
) -> tuple[list[tuple[pathlib.Path, bool]], list[str]]:
    """The pins of `job` against the other job's bind sources and its pins `theirs`, each with
    whether it is a file: for each such source S that lies strictly below a write path W of `job`,
    each path from W's child down to S that is no effective mount point of `job`'s binds, in that
    order. Then the refusals: one message for each such path at or below a write deny of `job`,
    which cannot be a pin."""
    rules = policy.rules(job)
    reads, writes, denies, deny_files, back = linux_lists(rules, home, harness)
    other = policy.rules(next(j for j in JOBS if j != job))
    files = {
        q
        for p in (*other.read_files, *other.write_files, *other.deny_write_files, *other.allow_write_files)
        if (q := home_path(p, home, harness)) is not None
    } | {p for p, file in theirs if file}
    sources = [p for ps in linux_lists(other, home, harness) for p in ps] + [p for p, _ in theirs]
    bound = effective([*reads, *writes, *denies, *deny_files, *back])
    denied = [*denies, *deny_files]
    found: list[tuple[pathlib.Path, bool]] = []
    refused: list[str] = []
    for s in sources:
        for w in writes:
            if s == w or not s.is_relative_to(w):
                continue
            parts = s.relative_to(w).parts
            for i in range(1, len(parts) + 1):
                p = w.joinpath(*parts[:i])
                if p in bound or any(p == q for q, _ in found):
                    continue
                below = [d for d in denied if p.is_relative_to(d)]
                if below:
                    refused.append(f"the pin {p} of {job} lies below its write deny {below[0]}")
                    continue
                found.append((p, p == s and s in files))
    return found, refused


def pins(
    policy: DaemonPolicy, job: str, home: pathlib.Path, harness: pathlib.Path
) -> list[tuple[pathlib.Path, bool]]:
    """The pins of `job`, each with whether it is a file. A pin is a path that the other job of
    JOBS binds, or that lies on the way to such a bind, in a tree that `job` writes. `job` binds
    each pin onto itself, so that in its namespace the pin is a mount point, which it can neither
    rename nor remove, and the other job's bind does not follow a link that `job` put there. A pin
    is a bind source too, so the pins of both jobs are computed against each other until no new
    pin appears. HarnessError for a pin at or below a write deny of `job`."""
    found: dict[str, list[tuple[pathlib.Path, bool]]] = {j: [] for j in JOBS}
    while True:
        new = {j: job_pins(policy, j, home, harness, found[next(o for o in JOBS if o != j)]) for j in JOBS}
        if all(new[j][0] == found[j] for j in JOBS):
            if new[job][1]:
                raise HarnessError(new[job][1][0])
            return found[job]
        found = {j: new[j][0] for j in JOBS}


def linux_dirs(
    policy: DaemonPolicy, job: str, home: pathlib.Path, harness: pathlib.Path
) -> list[pathlib.Path]:
    """The directories that must exist before `job` starts under `bwrap`: each directory write
    deny of its arguments, which `--ro-bind` binds and which the job could create were it missing,
    each `linux_write` path, which `--bind-try` skips when it is missing, and each pin that is a
    directory, which `--bind` binds. `deny_write_files` entries are excluded."""
    rules = policy.rules(job)
    _, _, denies, _, _ = linux_lists(rules, home, harness)
    return (
        denies
        + [q for p in rules.linux_write if (q := home_path(p, home, harness)) is not None]
        + [p for p, file in pins(policy, job, home, harness) if not file]
    )


def linux_files(
    policy: DaemonPolicy, job: str, home: pathlib.Path, harness: pathlib.Path
) -> list[pathlib.Path]:
    """The files that must exist before `job` starts under `bwrap`: each pin that is a file."""
    return [p for p, file in pins(policy, job, home, harness) if file]


def writable(
    writes: Sequence[pathlib.Path], pinned: Sequence[pathlib.Path]
) -> list[tuple[str, pathlib.Path]]:
    """The writable binds of a job, each with its flag: `--bind-try` for each of `writes`, in
    their order, and `--bind` for each pin of `pinned`, in its order, after the last bind at or
    above the pin and before the first bind after that one that lies strictly below the pin: no
    later bind covers the pin, and the pin covers no bind that the binds before it leave open."""
    group: list[tuple[str, pathlib.Path]] = [("--bind-try", p) for p in writes]
    for pin in pinned:
        lo = max((i + 1 for i, (_, q) in enumerate(group) if pin.is_relative_to(q)), default=0)
        at = next(
            (i for i in range(lo, len(group)) if group[i][1] != pin and group[i][1].is_relative_to(pin)),
            len(group),
        )
        group.insert(at, ("--bind", pin))
    return group


def gpu_devices(dev: pathlib.Path = pathlib.Path("/dev")) -> list[pathlib.Path]:
    """The host device nodes for CUDA and ROCm compute, without binding a device directory."""
    candidates = [
        dev / "nvidiactl",
        dev / "nvidia-uvm",
        dev / "nvidia-uvm-tools",
        dev / "kfd",
        *(p for p in dev.glob("nvidia*") if re.fullmatch(r"nvidia[0-9]+", p.name)),
        *(p for p in dev.glob("dri/renderD*") if re.fullmatch(r"renderD[0-9]+", p.name)),
    ]
    return sorted(p for p in candidates if not p.is_symlink() and p.is_char_device())


def bwrap_args(
    policy: DaemonPolicy, job: str, home: pathlib.Path, root: LinuxRoot, harness: pathlib.Path | None = None
) -> tuple[str, ...]:
    """The static arguments of `bwrap` for `job`, as the module docstring says. `harness` is the
    profile's `harness`, `home/Research/Harness` without it. HarnessError for an argument that
    holds a newline, because `jobbox` reads one argument per line."""
    rules = policy.rules(job)
    harness = harness or home / "Research" / "Harness"
    reads, writes, denies, deny_files, back = linux_lists(rules, home, harness)

    def bind(flag: str, paths: Sequence[pathlib.Path | str]) -> list[str]:
        return [x for p in paths for x in (flag, str(p), str(p))]

    args = [
        *BWRAP_START,
        *bind("--ro-bind-try", policy.linux_read),
        *(x for path, target in root.links for x in ("--symlink", target, path)),
        *bind("--ro-bind", root.dirs),
        "--tmpfs",
        str(home),
        *bind("--ro-bind-try", reads),
        *(
            x
            for flag, p in writable(writes, [p for p, _ in pins(policy, job, home, harness)])
            for x in bind(flag, [p])
        ),
        *bind("--ro-bind", denies),
        *bind("--ro-bind-try", deny_files),
        *bind("--bind-try", back),
        *bind("--dev-bind-try", gpu_devices() if job == "kaimon" else ()),
    ]
    for a in args:
        if "\n" in a:
            raise HarnessError(f"the bwrap argument {a!r} of {job} holds a newline")
    return tuple(args)


def linux_root(policy: DaemonPolicy, base: pathlib.Path = pathlib.Path("/")) -> LinuxRoot:
    """The host's entries of `linux_links`, read below `base`, the root `/` by default: a symbolic
    link gives `(path, target)`, a directory its path, and anything else, such as a missing entry,
    nothing."""
    links: list[tuple[str, str]] = []
    dirs: list[str] = []
    for p in policy.linux_links:
        entry = base / p[1:]
        if entry.is_symlink():
            links.append((p, str(entry.readlink())))
        elif entry.is_dir():
            dirs.append(p)
    return LinuxRoot(tuple(links), tuple(dirs))


def job_of(template: pathlib.Path) -> str | None:
    """The job of a template `sandbox/<job>.sb` or `sandbox/<job>.bwrap`, else None."""
    suffixes = (".sb", ".bwrap")
    return template.stem if template.parent.name == "sandbox" and template.suffix in suffixes else None


def getconf(name: str) -> str:
    """The value of `getconf name`; HarnessError for a getconf that is not on the PATH, fails, or
    prints other than one absolute path."""
    program = shutil.which("getconf")
    if program is None:
        raise HarnessError(f"getconf {name}: no getconf on the PATH")
    try:
        p = subprocess.run(
            [program, name],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            check=False,
        )
    except OSError as e:
        raise HarnessError(f"getconf {name}: cannot start {program}: {e.strerror}") from None
    value = p.stdout.strip()
    if p.returncode != 0:
        raise HarnessError(f"getconf {name}: exit {p.returncode}")
    if not value.startswith("/") or "\n" in value:
        raise HarnessError(f"getconf {name}: printed {value!r}, not one absolute path")
    return value


def render(template: pathlib.Path, home: pathlib.Path, harness: pathlib.Path) -> str:
    """The profile of the job of `template`, a path `sandbox/<job>.sb`, or the arguments of `bwrap`
    of the job of a path `sandbox/<job>.bwrap`, one per line, from the rule list beside it."""
    job = job_of(template)
    if job is None or job not in JOBS:
        raise HarnessError(f"{template}: no job {job!r}; the jobs are {', '.join(JOBS)}")
    policy = load(template.parent / "daemon.toml")
    if template.suffix == ".bwrap":
        return "".join(a + "\n" for a in bwrap_args(policy, job, home, linux_root(policy), harness))
    dirs = UserDirs(getconf("DARWIN_USER_TEMP_DIR"), getconf("DARWIN_USER_CACHE_DIR"))
    return profile(policy, job, home, dirs, harness)
