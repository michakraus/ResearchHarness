"""Refuse a shell command that writes a file inside a git working tree.

The check reads the command and denies a segment that writes a file that belongs to the internal
edit tools:

  * a **redirection**: `>`, `>>`, `>|`, `&>`, `>&`, which can follow any command at all, and
    `tee`, which writes without one;
  * an **in-place flag cluster**: `sed -Ei`, `perl -ni`, the `git add -nA` shape;
  * a **Python one-off**: `python3 -c`, `python3 - <<'EOF'`, whose code calls `open(p, 'w')` or
    `Path(p).write_text` on a path it can read: a literal, or a name bound once to one.

A quoted `>` is text and never a redirection. A heredoc body is cut out before the command is
read, so its lines are not segments.

A target is resolved against the call's working directory, every `cd` before it in the command,
and a leading variable that an earlier segment set on its own (`S=/x; cd $S`). A relative target
that only the call's working directory resolves is denied when the call names none. A scratch
root passes first, whatever is below it: `$TMPDIR`, `/tmp/`, `/private/tmp/`, `/var/folders/`,
`/dev/`, and `~/Research/.scratch/`. Then a target in a git working tree (a `.git` at or above it)
is refused unless `git check-ignore` says git ignores it. A target outside one, or relative after
a `cd` whose directory is unknown, is refused when it has a source suffix.

Out of its reach: a computed target (`> $OUT`, `open(f"{d}/x.jl", 'w')`, a name bound twice), a
Julia one-off, any other writer inside a string argument, and a `cd` inside a subshell, which is
taken to persist after the `)`.
"""

import ast
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from . import dir_track
from .contract import PASS, Call, Verdict, needs_cwd
from .paths import Mode, Place, place, work_tree
from .shell import (
    SEGMENT,
    Tokens,
    command_word,
    extract_heredocs,
    joined,
    lex,
    program,
)

# The redirection at the end of an operator run; what comes before it is a separator: `)>` closes
# a subshell and redirects it. `<` forms read, and are kept only to find the heredoc placeholder
# and to skip their target.
REDIRECT = re.compile(r"(&>>?|>>?[|&]?|<<<|<<-?|<>|<&?)$")
# Unquoted heredoc operator (excluding `<<<` here-strings) used in unparsed fallback checks.
HEREDOC_OP = re.compile(r"(?<!<)<<(?!<)")
CONTINUED_HEREDOC = re.compile(r"<(?:\\\n)+<")
PYTHON_WORD = re.compile(r"(?<![A-Za-z0-9_.-])python(?:3(?:\.[0-9]+)?)?(?![A-Za-z0-9_.-])", re.IGNORECASE)
MAX_RAW_CWDS = 8
MAX_RAW_VARS = 8

PLACEHOLDER = "__heredoc_{}__"

ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
LEADING_VARIABLE = re.compile(r"^\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))")

# The file kinds this tree edits with Read/Edit/Write: the rule outside a git working tree, and
# for a relative target whose directory is unknown.
SOURCE_SUFFIXES = (
    ".jl",
    ".md",
    ".toml",
    ".tex",
    ".bib",
    ".sty",
    ".cls",
    ".yml",
    ".yaml",
    ".json",
    ".py",
    ".sh",
    ".ipynb",
)

HOME = str(Path.home())
TMPDIR = os.environ.get("TMPDIR") or "/tmp"  # noqa: S108 -- the shell's default of $TMPDIR

# Writing under a scratch root is not editing the tree. `$TMPDIR/x` is recognised as the literal
# text it is. `~/Research/.scratch/` holds probe scripts and environments and no checkout, so it is
# a scratch root in each spelling, and a probe `git init` below it does not make it a work tree.
SCRATCH_PREFIXES = (
    "$TMPDIR",
    "${TMPDIR}",
    "/tmp/",  # noqa: S108 -- a scratch root
    "/private/tmp/",
    "/var/folders/",
    "/dev/",
    "~/Research/.scratch/",
    "$HOME/Research/.scratch/",
    "${HOME}/Research/.scratch/",
    HOME + "/Research/.scratch/",
    TMPDIR.rstrip("/") + "/",
)
# The absolute scratch roots, as names, for a path that the check has resolved.
SCRATCH_ROOTS = tuple(PurePosixPath(prefix).parts for prefix in SCRATCH_PREFIXES if prefix.startswith("/"))

# In-place editing is a flag on these, and the flag is what this check reads.
INPLACE_TOOLS = frozenset({"sed", "gsed", "perl", "awk", "gawk"})

# Options whose argument can be attached or in the next word; their values are not edit operands.
TAKES_VALUE = {
    "sed": frozenset("efl"),
    "gsed": frozenset("efl"),
    "perl": frozenset("IeE"),
    "awk": frozenset("efvFl"),
    "gawk": frozenset("efvFl"),
}
SCRIPT_OPTIONS = {
    "sed": frozenset("ef"),
    "gsed": frozenset("ef"),
    "perl": frozenset("eE"),
    "awk": frozenset("ef"),
    "gawk": frozenset("ef"),
}
# Only grant a scratch exception for option forms whose operand boundaries are known.
SIMPLE_OPTIONS = {
    "sed": frozenset("Enrsuz"),
    "gsed": frozenset("Enrsuz"),
    "perl": frozenset("anpwtWXT"),
    "awk": frozenset("bckNnOPSr"),
    "gawk": frozenset("bckNnOPSr"),
}
DYNAMIC_WORD = re.compile(r"[$`*?\[\]{}]")

PYTHON = re.compile(r"^python(3(\.[0-9]+)?)?$")

MESSAGE = """Refused: {segment}

`{detail}` writes a file in a git working tree through the shell. A shell rewrite reports
success whether or not it matched anything, and BSD `sed` differs from GNU in ways that
corrupt silently on macOS.

Use the internal edit tools instead:

    Edit    one file, one region
    Write   a new file, or a full replacement you have read first

For a mechanical change over many files, use Kaimon's `rename_symbol` or `edit_code`:
both abort the whole batch untouched on one failure and return the diff.

A scratch file is not this rule: write it under `$TMPDIR` or `~/Research/.scratch/` and it
passes. A log redirect there, `> ~/Research/.scratch/<task>/run.log 2>&1`, passes too.
"""


class Missing:
    """The working directory of a call that names none: a relative path cannot be resolved."""


MISSING = Missing()
type Cwd = Place | Missing | None  # None: a `cd` went to a directory that cannot be known


class NeedsCwdError(Exception):
    """A relative path that only the call's missing working directory resolves."""


type Segment = tuple[list[str], list[str], list[int]]


def cut_heredocs(command: str) -> tuple[str, list[str]]:
    """The command with confirmed heredoc bodies replaced by placeholders, and the bodies in order.

    When closed-grammar extraction cannot establish boundaries, return the unmodified command with
    no bodies so no line is removed before scanning.
    """
    extracted = extract_heredocs(command, placeholder=PLACEHOLDER)
    return (command, []) if extracted is None else extracted


def split(tokens: Tokens, placeholders: dict[str, int]) -> list[Segment]:
    """Group tokens into segments: (words, write targets, heredoc body indices)."""
    segments: list[Segment] = []
    words: list[str] = []
    writes: list[str] = []
    docs: list[int] = []
    index = 0
    while index < len(tokens):
        kind, text = tokens[index]
        index += 1
        if kind == "word":
            words.append(text)
            continue
        match = REDIRECT.search(text)
        separator = text[: match.start()] if match else text
        if separator:
            segments.append((words, writes, docs))
            words, writes, docs = [], [], []
        if not match:
            continue
        operator = match.group(1)
        if index >= len(tokens) or tokens[index][0] != "word":
            continue
        target = tokens[index][1]
        index += 1
        if operator.startswith("<") and operator != "<>":
            if target in placeholders:
                docs.append(placeholders[target])
        elif not (operator.endswith("&") and (target.isdigit() or target == "-")):
            writes.append(target)
    segments.append((words, writes, docs))
    return [segment for segment in segments if any(segment)]


def expand(path: str, variables: dict[str, str | None]) -> str | None:
    """The path with a leading `~` or a leading variable the command set expanded; None when
    anything is left that the shell computes."""
    if path == "~" or path.startswith("~/"):
        path = HOME + path[1:]
    match = LEADING_VARIABLE.match(path)
    if match:
        value = variables.get(match.group(1) or match.group(2))
        if value is not None:
            path = value + path[match.end() :]
    if any(char in path for char in "$*?`"):
        return None
    return path


def scratch(path: Place) -> bool:
    """True when the path is a scratch root or lies below one."""
    return any(path.starts(root) for root in SCRATCH_ROOTS)


@dataclass(frozen=True, slots=True)
class Target:
    """A write target, resolved: `root`, the work tree that holds it, or None; `text`, its path, and
    `below`, its path relative to `root`, both empty without a root; `refused`, whether a write to
    it outside a work tree is refused: it lies under no scratch root and its name has a source
    suffix."""

    root: str | None
    text: str
    below: str
    refused: bool


def target_of(start: Place | None, path: str) -> Target:
    """The write target `path`, relative to the working directory `start`, or absolute when
    `start` is None. Its work tree is the nearest directory at or above the target's directory that
    holds a `.git`; only a directory that exists can hold one. The verdict reads only the
    directories above the target, so the target's last name is joined, not read, unless it is
    `..`."""
    pure = PurePosixPath(path)
    if pure.name in ("", ".."):
        found = place(path, "plain") if start is None else start.go(path, "plain")
    else:
        directory = str(pure.parent)
        above = place(directory, "plain") if start is None else start.go(directory, "plain")
        found = above.joined(pure.name)
    if scratch(found):
        return Target(root=None, text="", below="", refused=False)
    tree = work_tree(found.parent(), "plain")
    if tree is None:
        return Target(root=None, text="", below="", refused=found.name.lower().endswith(SOURCE_SUFFIXES))
    return Target(
        root=tree.text(),
        text=found.text(),
        below=str(PurePosixPath(*found.names()[tree.size :])),
        refused=False,
    )


def ignored_alone(root: str, path: str) -> bool:
    """True when git ignores the path: a log under `runs/`, not a source file."""
    git = shutil.which("git")
    if git is None:
        return False
    try:
        result = subprocess.run(
            [git, "-c", "core.fsmonitor=false", "-C", root, "check-ignore", "-q", path],
            capture_output=True,
            timeout=2,
            check=False,
        )
    except OSError, subprocess.TimeoutExpired:
        return False
    return result.returncode == 0


def ignored_together(root: str, paths: dict[str, str]) -> dict[str, bool]:
    """Whether git ignores each path of `paths` in the work tree `root`, asked in one `git
    check-ignore`. Each path goes to git as its path relative to `root`, the value in `paths`,
    which git reads many times faster than an absolute path. A path with a NUL, which git cannot
    read from its input, is not ignored. A path that the answer leaves open, after git stops on a
    path outside the work tree, is left out."""
    asked: dict[str, bytes] = {}
    unreadable: dict[str, bool] = {}
    for path, below in paths.items():
        encoded = os.fsencode(below)
        if b"\0" in encoded:
            unreadable[path] = False
        else:
            asked[path] = encoded
    return unreadable | asked_together(root, asked)


def asked_together(root: str, asked: dict[str, bytes]) -> dict[str, bool]:
    """Whether git ignores each path of `asked`, given with its bytes, in one `git check-ignore`."""
    git = shutil.which("git")
    if git is None:
        return dict.fromkeys(asked, False)
    try:
        result = subprocess.run(
            [git, "-c", "core.fsmonitor=false", "-C", root, "check-ignore", "--stdin", "-z"],
            input=b"".join(encoded + b"\0" for encoded in asked.values()),
            capture_output=True,
            timeout=3,
            check=False,
        )
    except OSError, subprocess.TimeoutExpired:
        return {}
    found = set(result.stdout.split(b"\0"))
    complete = result.returncode in (0, 1)
    return {path: encoded in found for path, encoded in asked.items() if complete or encoded in found}


class Ignores:
    """The paths of a command that git ignores, asked once per work tree.

    A first reading of the command collects each path that it asks about and takes it as ignored;
    `ask` then runs one `git check-ignore` per work tree for all of them, and the second reading
    finds each answer here, so a command that writes many files spawns git once per work tree. A
    path that the answer leaves open is asked alone."""

    def __init__(self) -> None:
        self.collecting = True
        self.pending: dict[str, dict[str, str]] = {}
        self.known: dict[str, bool] = {}

    def ignored(self, root: str, path: str, below: str) -> bool:
        """Whether git ignores `path`, whose path relative to the work tree `root` is `below`."""
        if self.collecting:
            self.pending.setdefault(root, {})[path] = below
            return True
        found = self.known.get(path)
        return ignored_alone(root, path) if found is None else found

    def ask(self) -> None:
        self.collecting = False
        for root, paths in self.pending.items():
            self.known.update(ignored_together(root, paths))


def tree_write(
    target: str,
    cwd: Cwd,
    variables: dict[str, str | None],
    ignores: Ignores,
    *,
    cwd_overflow: bool = False,
) -> bool:
    """True when writing the target writes a file inside a git working tree."""
    if not target or target.startswith(SCRATCH_PREFIXES):
        return False
    path = expand(target, variables)
    if path is None:
        return False
    if not PurePosixPath(path).is_absolute():
        if cwd_overflow:
            return True
        if isinstance(cwd, Missing):
            raise NeedsCwdError
        if cwd is None:
            return path.lower().endswith(SOURCE_SUFFIXES)
        written = target_of(cwd, path)
    else:
        written = target_of(None, path)
    if written.root is not None:
        return not ignores.ignored(written.root, written.text, written.below)
    return written.refused


def scratch_file(
    target: str,
    cwd: Cwd,
    variables: dict[str, str | None],
    *,
    cwd_overflow: bool = False,
) -> bool:
    """True when the target is known to lie under a scratch root."""
    path = expand(target, variables)
    if not path or path.startswith(("-", "~")) or DYNAMIC_WORD.search(path):
        return False
    if not PurePosixPath(path).is_absolute():
        if cwd_overflow:
            return False
        if isinstance(cwd, Missing):
            raise NeedsCwdError
        if cwd is None:
            return False
    return scratch((cwd if isinstance(cwd, Place) else Place.anchor()).go(path, "plain"))


def change_directory(words: list[str], cwd: Cwd, variables: dict[str, str | None]) -> Cwd:
    """The directory after `cd`: None when it cannot be known, MISSING when it is relative to the
    call's missing working directory."""
    move = dir_track.cd_move(words)
    if move.target is None:
        return None
    target = expand(move.target, variables)
    if target is None:
        return None
    mode: Mode = "real" if move.physical else "plain"
    if PurePosixPath(target).is_absolute():
        return place(target, mode)
    if cwd is None or isinstance(cwd, Missing):
        return cwd
    start = place(cwd.text(), "real") if move.physical else cwd
    return start.go(target, mode)


def short_option(tool: str, option: str) -> tuple[bool, str, str]:
    """Whether the leading flags are understood, and the option and tail that consume a value."""
    known = True
    for offset, letter in enumerate(option[1:], 2):
        if letter == "i" or letter in TAKES_VALUE[tool]:
            return known, letter, option[offset:]
        if tool == "perl" and letter in "MmFD":
            return False, "", ""
        known &= letter in SIMPLE_OPTIONS[tool]
    return known, "", ""


def inplace_value(tool: str, suffix: str, arguments: list[str], index: int) -> tuple[bool, int]:
    """Whether the in-place option has a known value and where options resume."""
    if tool in ("awk", "gawk"):
        if not suffix and index < len(arguments):
            return arguments[index] == "inplace", index + 1
        return suffix == "inplace", index
    # BSD sed takes an empty word as its no-backup suffix. With an explicit script, GNU sed
    # sees that word as an empty filename, which cannot be edited.
    if tool == "sed" and not suffix and index < len(arguments):
        if arguments[index] == "":
            return True, index + 1
        if arguments[index].startswith("-"):
            return False, index
    return "/" not in suffix and not DYNAMIC_WORD.search(suffix), index


def inplace(tool: str, arguments: list[str]) -> tuple[str, list[str] | None] | None:
    """The in-place flag and its file operands, or unknown operands for ambiguous syntax."""
    flag = None
    known = True
    script = False
    needs_script = False
    index = 0
    while index < len(arguments):
        option = arguments[index]
        if option == "--":
            index += 1
            break
        if not option.startswith("-") or option == "-":
            break
        index += 1
        if option.startswith("--"):
            name, _, value = option.partition("=")
            if name == "--in-place" and tool in ("sed", "gsed"):
                flag = option
                known &= not ("/" in value or DYNAMIC_WORD.search(value))
            else:
                known = False
            continue
        understood, letter, value = short_option(tool, option)
        known &= understood
        if letter == "i":
            flag = option
            understood, after = inplace_value(tool, value, arguments, index)
            known &= understood
            needs_script |= tool == "sed" and after > index
            index = after
        elif letter:
            script |= letter in SCRIPT_OPTIONS[tool]
            if not value:
                value = arguments[index] if index < len(arguments) else ""
                index += 1
            known &= not DYNAMIC_WORD.search(value)
    if flag is None:
        return None
    known &= script or not needs_script
    if not script and index < len(arguments):
        known &= not DYNAMIC_WORD.search(arguments[index])
        index += 1
    return flag, arguments[index:] if known else None


def python_code(words: list[str], bodies: list[str]) -> str | None:
    """The code a `python3` segment runs from its command line, or None."""
    if "-c" in words:
        index = words.index("-c")
        return words[index + 1] if index + 1 < len(words) else None
    scripts = [word for word in words[1:] if not word.startswith("-")]
    if bodies and not scripts:
        return bodies[0]
    return None


def bindings(tree: ast.AST) -> dict[str, str]:
    """The names bound exactly once, by a plain assignment, to a string literal."""
    bound: dict[str, str] = {}
    seen: set[str] = set()
    for node in ast.walk(tree):
        targets: list[ast.expr]
        value: ast.expr | None = None
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.Delete):
            targets = node.targets
        elif isinstance(
            node, (ast.AugAssign, ast.AnnAssign, ast.For, ast.AsyncFor, ast.NamedExpr, ast.comprehension)
        ):
            targets = [node.target]
        else:
            continue
        for target in targets:
            if not isinstance(target, ast.Name):
                continue
            if target.id in seen or not isinstance(node, ast.Assign):
                bound.pop(target.id, None)
            elif isinstance(value, ast.Constant) and isinstance(value.value, str):
                bound[target.id] = value.value
            seen.add(target.id)
    return bound


def python_writes(code: str) -> list[tuple[str, str]]:
    """(path, detail) for each file the code opens for writing by a readable path."""
    try:
        tree = ast.parse(code)
    except SyntaxError, ValueError:
        return []
    bound = bindings(tree)

    def literal(node: ast.expr | None) -> str | None:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.Name):
            return bound.get(node.id)
        return None

    def name(node: ast.expr) -> str | None:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            return node.attr
        return None

    found: list[tuple[str, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if name(node.func) == "open" and node.args:
            given = (
                node.args[1]
                if len(node.args) > 1
                else next((keyword.value for keyword in node.keywords if keyword.arg == "mode"), None)
            )
            mode = literal(given) if given is not None else "r"
            path = literal(node.args[0])
            if path and mode and set(mode) & set("wax+"):
                found.append((path, f"open({path!r}, {mode!r})"))
        elif (
            isinstance(node.func, ast.Attribute)
            and node.func.attr in ("write_text", "write_bytes")
            and isinstance(node.func.value, ast.Call)
            and name(node.func.value.func) == "Path"
            and node.func.value.args
        ):
            path = literal(node.func.value.args[0])
            if path:
                found.append((path, f"Path({path!r}).{node.func.attr}"))
    return found


def _leading_var(path: str) -> str | None:
    """The leading `$NAME` or `${NAME}` variable name of `path`, or None."""
    match = LEADING_VARIABLE.match(path)
    return None if match is None else (match.group(1) or match.group(2))


@dataclass(frozen=True, slots=True)
class _VarScope:
    """Variable bindings, optional pre-heredoc values, and overflow flags for scanning."""

    live: dict[str, str | None]
    saved: dict[str, list[str | None]] | None = None
    overflow: frozenset[str] | set[str] = frozenset()
    cwd_overflow: bool = False


def var_candidates(path: str, scope: _VarScope) -> list[dict[str, str | None]]:
    """Bindings to check for `path`: live binding plus any distinct saved pre-heredoc values."""
    if scope.saved is None:
        return [scope.live]
    name = _leading_var(path)
    if name is None:
        return [scope.live]
    saved = scope.saved.get(name)
    if not saved:
        return [scope.live]
    live_val = scope.live.get(name)
    bindings_list: list[dict[str, str | None]] = [{name: live_val}]
    bindings_list.extend({name: val} for val in saved if val != live_val)
    return bindings_list


def any_tree_write(target: str, cwd: Cwd, scope: _VarScope, ignores: Ignores) -> bool:
    """True when `target` writes inside a git working tree under any candidate binding."""
    name = _leading_var(target)
    if name is not None and name in scope.overflow:
        return True
    need_cwd = False
    for binding in var_candidates(target, scope):
        try:
            if tree_write(target, cwd, binding, ignores, cwd_overflow=scope.cwd_overflow):
                return True
        except NeedsCwdError:
            need_cwd = True
    if need_cwd:
        raise NeedsCwdError
    return False


def all_scratch_file(target: str, cwd: Cwd, scope: _VarScope) -> bool:
    """True when `target` lies under a scratch root under every candidate binding."""
    name = _leading_var(target)
    if name is not None and name in scope.overflow:
        return False
    need_cwd = False
    for binding in var_candidates(target, scope):
        try:
            if not scratch_file(target, cwd, binding, cwd_overflow=scope.cwd_overflow):
                return False
        except NeedsCwdError:
            need_cwd = True
    if need_cwd:
        raise NeedsCwdError
    return True


def offence(
    segment: Segment, bodies: list[str], cwd: Cwd, variables: _VarScope, ignores: Ignores
) -> str | None:
    """The text that makes this segment a shell file write, or None."""
    words, writes, docs = segment
    for target in writes:
        if any_tree_write(target, cwd, variables, ignores):
            return "> " + target
    at = command_word(words)
    if at is None:
        return None
    head = program(words[at])
    if head in INPLACE_TOOLS:
        edit = inplace(head, words[at + 1 :])
        if edit is not None:
            flag, files = edit
            assigned = any(ASSIGNMENT.match(word) for word in words[:at])
            if assigned or not files or not all(all_scratch_file(path, cwd, variables) for path in files):
                return flag
    words = words[at:]
    if head == "tee":
        for word in words[1:]:
            if not word.startswith("-") and any_tree_write(word, cwd, variables, ignores):
                return "tee " + word
    if PYTHON.match(head):
        code = python_code(words, [bodies[i] for i in docs])
        for path, detail in python_writes(code) if code else []:
            if tree_write(path, cwd, {}, ignores, cwd_overflow=variables.cwd_overflow):
                return detail
    return None


def segments_of(text: str, placeholders: dict[str, int]) -> list[Segment]:
    """The segments of the command without its heredoc bodies; a text whose quotes do not balance is
    split on the separators first."""
    tokens = lex(text)
    if tokens is not None:
        return split(tokens, placeholders)
    found: list[Segment] = []
    for raw in SEGMENT.split(text):
        part = lex(raw)
        if part is not None:
            found.extend(split(part, placeholders))
    return found


def split_raw(tokens: Tokens) -> list[tuple[Segment, bool]]:
    """Group raw tokens into `(segment, has_heredoc)` pairs for unparsed fallback scanning."""
    segments: list[tuple[Segment, bool]] = []
    words: list[str] = []
    writes: list[str] = []
    has_heredoc = False
    index = 0
    while index < len(tokens):
        kind, text = tokens[index]
        index += 1
        if kind == "word":
            words.append(text)
            if ("$(" in text or "`" in text) and HEREDOC_OP.search(text):
                has_heredoc = True
            continue
        match = REDIRECT.search(text)
        separator = text[: match.start()] if match else text
        if separator:
            if words or writes or has_heredoc:
                segments.append(((words, writes, []), has_heredoc))
            words, writes, has_heredoc = [], [], False
        if not match:
            continue
        operator = match.group(1)
        if operator in ("<<", "<<-") or (
            operator == "<" and index < len(tokens) and tokens[index] == ("op", "<")
        ):
            has_heredoc = True
        if index >= len(tokens) or tokens[index][0] != "word":
            continue
        target = tokens[index][1]
        index += 1
        if operator.startswith("<") and operator != "<>":
            continue
        if not (operator.endswith("&") and (target.isdigit() or target == "-")):
            writes.append(target)
    if words or writes or has_heredoc:
        segments.append(((words, writes, []), has_heredoc))
    return segments


def raw_segments_of(text: str) -> list[tuple[Segment, bool]]:
    """Segments of an unparsed command, paired with whether each introduces a `<<` heredoc."""
    tokens = lex(text)
    if tokens is not None:
        return split_raw(tokens)
    first_cont = CONTINUED_HEREDOC.search(text)
    cont_at = -1 if first_cont is None else first_cont.start()
    found: list[tuple[Segment, bool]] = []
    start = 0
    spans = [sep.span() for sep in SEGMENT.finditer(text)]
    spans.append((len(text), len(text)))
    for end, next_start in spans:
        raw = text[start:end]
        has_cont = start <= cont_at < end
        start = next_start
        chunk_heredoc = has_cont or HEREDOC_OP.search(raw) is not None
        part = lex(raw)
        chunk_segments: list[tuple[Segment, bool]] = split_raw(part) if part is not None else []
        if chunk_heredoc and chunk_segments:
            seg, _ = chunk_segments[0]
            chunk_segments[0] = (seg, True)
        elif chunk_heredoc:
            empty: Segment = ([], [], [])
            chunk_segments = [(empty, True)]
        found.extend(chunk_segments)
    return found


def _same_cwd(left: Cwd, right: Cwd) -> bool:
    """True when two tracked directories represent the same state, in O(1) without calling `.text()`."""
    if left is right:
        return True
    return isinstance(left, Place) and isinstance(right, Place) and left.same(right)


def _add_unique_cwd(cwds: list[Cwd], candidate: Cwd) -> None:
    """Append `candidate` to `cwds` when no equivalent directory is already present."""
    if not any(_same_cwd(existing, candidate) for existing in cwds):
        cwds.append(candidate)


@dataclass(slots=True)
class _RawState:
    """Live and pre-heredoc snapshot state tracked during unparsed fallback scanning."""

    live_cwd: Cwd
    live_vars: dict[str, str | None]
    saved_cwds: list[Cwd]
    saved_vars: dict[str, list[str | None]]
    seen_heredoc: bool = False
    cwd_overflow: bool = False
    var_overflow: set[str] = field(default_factory=set)

    def candidate_cwds(self) -> list[Cwd]:
        """`live_cwd` plus any distinct saved directories."""
        cwds = [self.live_cwd]
        cwds.extend(saved for saved in self.saved_cwds if not _same_cwd(saved, self.live_cwd))
        return cwds

    def add_cwd(self, candidate: Cwd) -> None:
        """Record `candidate` in bounded `saved_cwds`, setting `cwd_overflow` past the cap."""
        if any(_same_cwd(existing, candidate) for existing in self.saved_cwds):
            return
        if len(self.saved_cwds) < MAX_RAW_CWDS:
            self.saved_cwds.append(candidate)
        else:
            self.cwd_overflow = True

    def add_var(self, key: str, value: str | None, prior: str | None) -> None:
        """Record `value` for `key` in bounded `saved_vars`, recording overflow in `var_overflow`."""
        values = self.saved_vars.get(key)
        if values is None:
            values = [prior]
            self.saved_vars[key] = values
        if value in values:
            return
        if len(values) < MAX_RAW_VARS:
            values.append(value)
        else:
            self.var_overflow.add(key)

    def mark_heredoc(self) -> None:
        """Record that an unparsed `<<`/`<<-` appeared and snapshot `live_cwd`."""
        self.seen_heredoc = True
        self.add_cwd(self.live_cwd)

    def apply_cd(self, words: list[str]) -> None:
        """Update `live_cwd`, preserving `prev_cwd` on unknown or dialect-flagged `cd` forms and
        non-destructively advancing `saved_cwds` after a heredoc."""
        prev_live = self.live_cwd
        self.live_cwd = change_directory(words, self.live_cwd, self.live_vars)
        move = dir_track.cd_move(words)
        if not self.seen_heredoc:
            keep_prev = move.target is None or move.dialect_flag
            next_saved: list[Cwd] = []
            if keep_prev:
                _add_unique_cwd(next_saved, prev_live)
            for saved in self.saved_cwds:
                if keep_prev:
                    _add_unique_cwd(next_saved, saved)
                _add_unique_cwd(next_saved, change_directory(words, saved, self.live_vars))
            if len(next_saved) > MAX_RAW_CWDS:
                self.cwd_overflow = True
                next_saved = next_saved[:MAX_RAW_CWDS]
            self.saved_cwds = next_saved
            return
        if move.target is None:
            self.add_cwd(None)
            return
        src_var = _leading_var(move.target)
        if src_var is not None and src_var in self.var_overflow:
            self.cwd_overflow = True
        bases = list(self.saved_cwds)
        scope = _VarScope(self.live_vars, self.saved_vars, self.var_overflow)
        for binding in var_candidates(move.target, scope):
            for base in bases:
                self.add_cwd(change_directory(words, base, binding))

    def apply_assignments(self, words: list[str]) -> None:
        """Update `live_vars`, retaining pre-heredoc values in `saved_vars` after a heredoc."""
        for word in words:
            key, value = word.split("=", 1)
            prior = self.live_vars.get(key)
            expanded_live = expand(value, self.live_vars)
            if self.seen_heredoc:
                src_var = _leading_var(value)
                if src_var is not None and src_var in self.var_overflow:
                    self.var_overflow.add(key)
                scope = _VarScope(self.live_vars, self.saved_vars)
                for binding in var_candidates(value, scope):
                    self.add_var(key, expand(value, binding), prior)
            self.live_vars[key] = expanded_live


def raw_scan(segments: list[tuple[Segment, bool]], cwd: Cwd, ignores: Ignores) -> Verdict:
    """Scan unmodified segments, retaining both pre-heredoc snapshots and live updates after `<<`."""
    state = _RawState(cwd, {"HOME": HOME, "TMPDIR": TMPDIR}, [], {})
    need_cwd = False
    for segment, has_heredoc in segments:
        words = segment[0]
        scope = _VarScope(
            state.live_vars,
            state.saved_vars if state.seen_heredoc else None,
            state.var_overflow,
            state.cwd_overflow,
        )
        for current_cwd in state.candidate_cwds():
            try:
                detail = offence(segment, [], current_cwd, scope, ignores)
            except NeedsCwdError:
                need_cwd = True
                continue
            if detail:
                shown = " ".join(words + [">" + target for target in segment[1]])
                return Verdict("deny", MESSAGE.format(segment=shown, detail=detail))
        if has_heredoc:
            state.mark_heredoc()
        if words and words[0] == "cd":
            state.apply_cd(words)
        elif words and all(ASSIGNMENT.match(word) for word in words):
            state.apply_assignments(words)
    if need_cwd and not (ignores.collecting and ignores.pending):
        raise NeedsCwdError
    return PASS


def evaluate_raw(command: str, cwd: Cwd) -> Verdict:
    """Run the two-pass ignore-aware raw scan on an unmodified command."""
    segments = raw_segments_of(command)
    ignores = Ignores()
    try:
        verdict = raw_scan(segments, cwd, ignores)
        if ignores.pending:
            ignores.ask()
            verdict = raw_scan(segments, cwd, ignores)
    except NeedsCwdError:
        return needs_cwd("shell-write", command)
    return verdict


def evaluate(command: str, segments: list[Segment], bodies: list[str], cwd: Cwd) -> Verdict:
    """Run the two-pass ignore-aware scan on `segments`."""
    ignores = Ignores()
    try:
        verdict = scan(segments, bodies, cwd, ignores)
        if ignores.pending:
            ignores.ask()
            verdict = scan(segments, bodies, cwd, ignores)
    except NeedsCwdError:
        return needs_cwd("shell-write", command)
    return verdict


def check(call: Call) -> Verdict:
    """Deny a shell write to a file in a git working tree."""
    command = call.command
    # A cheap reject for the commands this check can never refuse. `-i` is not the test: `sed -Ei`
    # holds no `-i` substring, which is the whole reason the cluster case needs a parser.
    keywords = joined(command)
    if not (
        ">" in keywords
        or "tee" in keywords
        or "python" in keywords.lower()
        or any(t in keywords for t in INPLACE_TOOLS)
    ):
        return PASS
    cwd: Cwd = MISSING if call.cwd is None else place(call.cwd, "plain")
    extracted = extract_heredocs(command, placeholder=PLACEHOLDER)
    if extracted is not None:
        text, bodies = extracted
        segments = segments_of(text, {PLACEHOLDER.format(i): i for i in range(len(bodies))})
        return evaluate(command, segments, bodies, cwd)
    raw_verdict = evaluate_raw(command, cwd)
    if raw_verdict.decision == "deny":
        return raw_verdict
    # `extract_heredocs` returns `None` only when `command` holds `<<` or backslash-continued `<<`.
    if PYTHON_WORD.search(keywords):
        return Verdict("deny", MESSAGE.format(segment="python heredoc", detail="python heredoc"))
    return raw_verdict


def scan(segments: list[Segment], bodies: list[str], cwd: Cwd, ignores: Ignores) -> Verdict:
    """The verdict on the segments of a command, read in order from the working directory `cwd`."""
    # A variable set by a segment of its own persists; `$TMPDIR` is a scratch root.
    cwds: list[Cwd] = [cwd]
    cwd_overflow = False
    variables: dict[str, str | None] = {"HOME": HOME, "TMPDIR": TMPDIR}
    need_cwd = False
    for segment in segments:
        words = segment[0]
        scope = _VarScope(variables, cwd_overflow=cwd_overflow)
        for current_cwd in cwds:
            try:
                detail = offence(segment, bodies, current_cwd, scope, ignores)
            except NeedsCwdError:
                need_cwd = True
                continue
            if detail:
                shown = " ".join(words + [">" + target for target in segment[1]])
                return Verdict("deny", MESSAGE.format(segment=shown, detail=detail))
        if words and words[0] == "cd":
            move = dir_track.cd_move(words)
            keep_prev = move.target is None or move.dialect_flag
            next_cwds: list[Cwd] = []
            for current_cwd in cwds:
                moved = change_directory(words, current_cwd, variables)
                if keep_prev:
                    _add_unique_cwd(next_cwds, current_cwd)
                _add_unique_cwd(next_cwds, moved)
            if len(next_cwds) > MAX_RAW_CWDS:
                cwd_overflow = True
                next_cwds = next_cwds[:MAX_RAW_CWDS]
            cwds = next_cwds
        elif words and all(ASSIGNMENT.match(word) for word in words):
            for word in words:
                key, value = word.split("=", 1)
                variables[key] = expand(value, variables)
    if need_cwd and not (ignores.collecting and ignores.pending):
        raise NeedsCwdError
    return PASS
