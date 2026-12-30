"""The git configuration of the forge token store, which `harness install` renders.

The token store `~/.config/research-harness/forge/<host>/<name>.store` holds one token per file,
mode 600, in the format of git's `credential-store`: one line `https://<user>:<token>@<host>`.
`<name>` is an owner of the host, a GitHub account or organisation or a GitLab group, or `default`
for every other owner of the host. The owners are the file names, so the harness names none.

`render(store)` gives the git configuration of the store at `store`. Per host directory, in the
order of the names: a section `[credential "https://<host>"]` with an empty `helper`, which clears
every helper before it, and, where `default.store` exists, the get-only helper of that file; then,
for each other `<name>.store`, a section `[credential "https://<host>/<name>"]` with an empty
`helper` and the get-only helper of that file. Then, when the directory `github.com` exists,
`[credential "https://gist.github.com"]` with an empty `helper` only, so that no token reaches a
gist. git applies the helpers of every section whose URL matches, in the order of the
configuration, and matches the path by whole components and with case; so each owner gets its own
token and every other owner of the host the default's, or none. The get-only helper,
`!f() { test "$1" = get && exec git credential-store --file <file> get; }; f`, answers `get` from
the file and never writes it: a plain `store --file` erases the file's line on a `reject`, as
after a token that expired.

`render` exits 2, with one line that names the path, on a store or host directory that it cannot
list, a host directory whose name is no host name in lower case, a `<name>` outside
`[A-Za-z0-9-]+` or starting with `-`, a store file, after symbolic links, that is no regular file
or that the group or others can read (the line names its mode), a store file that it cannot read,
and a store file whose bytes are not the one line `https://<user>:<token>@<host>` with `<host>`
its directory's name (a CR before the line feed included), `<user>` free of `:`, `/`, `@`, `%`,
white space and NUL, and `<token>` of `[A-Za-z0-9_.-]` only. It names no token.

`plan_files(home)` plans the rendered file at `~/.config/research-harness/forge.gitconfig`, mode
600, beside the store and not inside it: git exits fatal on an `include` that it cannot read, and
the store is a read deny of Claude Code's sandbox. Without the store directory it plans nothing.
`notice(home)` is the one line that `harness install` prints when the store exists and
`~/.gitconfig` holds no `include.path` of the rendered file.

The module has no subcommand; its cases run in `harness test`.
"""

import os
import pathlib
import re
import shlex
import shutil
import stat
import subprocess

from . import HarnessError, network

# The token store and the rendered file, relative to the home directory.
STORE = pathlib.PurePosixPath(".config", "research-harness", "forge")
RENDERED = pathlib.PurePosixPath(".config", "research-harness", "forge.gitconfig")
RENDERED_MODE = 0o600
# The store file of every owner without a file of its own.
DEFAULT = "default"
SUFFIX = ".store"
GITHUB = "github.com"
GIST = "gist.github.com"
# An owner's name: letters, digits and `-`, not starting with `-`.
OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")
# A host name in lower case, as the gh wrapper and sandbox/agentbox look it up: labels of
# letters, digits and `-`, each starting and ending with a letter or a digit, joined by dots.
HOST = network.LOWER_HOST
# The one line of a store file, aligned with sandbox/agentbox: <user> free of :, /, @, %, white
# space and NUL, <token> of letters, digits, _, . and -, and the host compared with the directory's
# name.
LINE = re.compile(r"https://[^:/@%\s\0]+:[A-Za-z0-9_.-]+@([^/@\s]+)\n?")
# The bits of a store file's mode that let the group or others read it.
READABLE = stat.S_IRGRP | stat.S_IROTH
GIT = shutil.which("git") or "git"


def render(store: pathlib.Path) -> str:
    """The git configuration of the token store at `store`, as the docstring of this module
    describes it; exits 2 on a file or a directory that it refuses."""
    lines = [
        "# The credential helpers of the forge token store, rendered by `harness install`. Include",
        "# this file after the credential lines of ~/.gitconfig.",
    ]
    hosts = [p for p in listed(store) if p.is_dir()]
    for directory in hosts:
        if not HOST.fullmatch(directory.name):
            raise HarnessError(
                f"{directory} is a directory of the token store whose name is no host name in lower case"
            )
        files = {
            p.name.removesuffix(SUFFIX): checked(p) for p in listed(directory) if p.name.endswith(SUFFIX)
        }
        lines += section(f"https://{directory.name}", files.get(DEFAULT))
        lines += [
            line
            for name, path in files.items()
            if name != DEFAULT
            for line in section(f"https://{directory.name}/{name}", path)
        ]
    if store / GITHUB in hosts:
        lines += section(f"https://{GIST}", None)
    return "".join(f"{line}\n" for line in lines)


def listed(directory: pathlib.Path) -> list[pathlib.Path]:
    """The entries of `directory`, sorted by name; exits 2, naming it, where it cannot be listed."""
    try:
        return sorted(directory.iterdir())
    except OSError as e:
        raise HarnessError(f"{directory} cannot be listed: {e.strerror}") from None


def checked(path: pathlib.Path) -> pathlib.Path:
    """`path`, a store file whose name, kind, mode and line `render` accepts; exits 2 otherwise,
    with one line that names the file, and its mode where that is the cause."""
    name = path.name.removesuffix(SUFFIX)
    if not OWNER.fullmatch(name):
        raise HarnessError(
            f"{path}: {name!r} is no owner's name, which holds letters, digits and -, and starts with no -"
        )
    try:
        st = path.stat()
    except OSError as e:
        raise HarnessError(f"{path} cannot be read: {e.strerror}") from None
    # A FIFO would block the read for ever.
    if not stat.S_ISREG(st.st_mode):
        raise HarnessError(f"{path} is no regular file")
    mode = stat.S_IMODE(st.st_mode)
    if mode & READABLE:
        raise HarnessError(
            f"{path} has mode {mode:03o}: the group or others can read its token; chmod 600 it"
        )
    try:
        # Bytes, decoded with no newline translation: git keeps a CR, so a CR LF line gives git no
        # password, and the check refuses it.
        text = path.read_bytes().decode()
    except (OSError, UnicodeDecodeError) as e:
        raise HarnessError(f"{path} cannot be read: {e.__class__.__name__}") from None
    found = LINE.fullmatch(text)
    if found is None or found.group(1) != path.parent.name:
        raise HarnessError(
            f"{path} does not hold the one line https://<user>:<token>@{path.parent.name} of its directory"
        )
    return path


def section(url: str, path: pathlib.Path | None) -> list[str]:
    """The lines of the section of `url`: the empty `helper`, then the get-only helper of the store
    file `path` where it is given."""
    lines = [f'[credential "{url}"]', "\thelper ="]
    if path is not None:
        helper = (
            f'!f() {{ test "$1" = get && exec git credential-store --file {shlex.quote(str(path))} get; }}; f'
        )
        # A value of a git configuration file escapes \ and " inside its double quotes.
        quoted = helper.replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'\thelper = "{quoted}"')
    return lines


def plan_files(home: pathlib.Path) -> list[tuple[pathlib.Path, bytes, int | None, str]]:
    """The rendered file of the token store below `home`, [(destination, bytes, mode, label)], or
    [] where the store directory does not exist."""
    store = home / STORE
    if not store.is_dir():
        return []
    return [(home / RENDERED, render(store).encode(), RENDERED_MODE, f"~/{RENDERED}")]


def notice(home: pathlib.Path) -> str | None:
    """The notice line when the token store below `home` exists and `~/.gitconfig` holds no
    `include.path` of the rendered file, else None. git reads the paths, with `~` expanded; a
    relative path is relative to the home directory, as git reads it in ~/.gitconfig."""
    if not (home / STORE).is_dir():
        return None
    p = subprocess.run(
        [GIT, "config", "--file", str(home / ".gitconfig"), "--path", "--get-all", "include.path"],
        capture_output=True,
        text=True,
        # No `GIT_*` variable of the caller: a `GIT_DIR` that a git hook exports names another repository.
        env={**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "HOME": str(home)},
        timeout=60,
        check=False,
    )
    included = [home / line for line in p.stdout.splitlines()] if p.returncode == 0 else []
    if home / RENDERED in included:
        return None
    return (
        f"NOTICE: ~/.gitconfig does not include ~/{RENDERED}, so git uses none of the forge tokens; add "
        f"`[include] path = ~/{RENDERED}` after its credential lines"
    )
