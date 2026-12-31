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
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from . import dir_track
from .contract import PASS, Call, Verdict, needs_cwd, strongest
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
# Unquoted heredoc operator (excluding `<<<` here-strings) used to freeze `cwd` in raw fallback.
HEREDOC_OP = re.compile(r"(?<!<)<<(?!<)")
# Candidate heredoc opener for non-destructive per-line `python` body scanning when strict
# `extract_heredocs` returns None: accepts CRLF (`\r`) and numeric/colon/empty quoted delimiters,
# and rejects `<<<` here-strings.
CANDIDATE_HEREDOC = re.compile(
    r"""(?<!<)<<(?!<)(-?)[ \t]*(?:(['"])([^\r\n'"]*)\2|\\?([^\s\r\n;&|<>()]+))(?=[ \t\r\n;&|<>()]|$)"""
)
PYTHON_WORD = re.compile(r"(?<![A-Za-z0-9_.-])python(?:3(?:\.[0-9]+)?)?(?![A-Za-z0-9_.-])")
MIN_CANDIDATE_ERROR_LINES = 64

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


def tree_write(target: str, cwd: Cwd, variables: dict[str, str | None], ignores: Ignores) -> bool:
    """True when writing the target writes a file inside a git working tree."""
    if not target or target.startswith(SCRATCH_PREFIXES):
        return False
    path = expand(target, variables)
    if path is None:
        return False
    if not PurePosixPath(path).is_absolute():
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


def scratch_file(target: str, cwd: Cwd, variables: dict[str, str | None]) -> bool:
    """True when the target is known to lie under a scratch root."""
    path = expand(target, variables)
    if not path or path.startswith(("-", "~")) or DYNAMIC_WORD.search(path):
        return False
    if not PurePosixPath(path).is_absolute():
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


def _parse_python_writes(code: str) -> list[tuple[str, str]] | None:
    """(path, detail) for each file `code` opens for writing, or None when `code` does not parse."""
    try:
        tree = ast.parse(code)
    except SyntaxError, ValueError:
        return None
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


def python_writes(code: str) -> list[tuple[str, str]]:
    """(path, detail) for each file the code opens for writing by a readable path."""
    return _parse_python_writes(code) or []


def offence(
    segment: Segment, bodies: list[str], cwd: Cwd, variables: dict[str, str | None], ignores: Ignores
) -> str | None:
    """The text that makes this segment a shell file write, or None."""
    words, writes, docs = segment
    for target in writes:
        if tree_write(target, cwd, variables, ignores):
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
            if assigned or not files or not all(scratch_file(path, cwd, variables) for path in files):
                return flag
    words = words[at:]
    if head == "tee":
        for word in words[1:]:
            if not word.startswith("-") and tree_write(word, cwd, variables, ignores):
                return "tee " + word
    if PYTHON.match(head):
        code = python_code(words, [bodies[i] for i in docs])
        for path, detail in python_writes(code) if code else []:
            if tree_write(path, cwd, {}, ignores):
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
        if operator in ("<<", "<<-"):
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
    found: list[tuple[Segment, bool]] = []
    for raw in SEGMENT.split(text):
        chunk_heredoc = HEREDOC_OP.search(raw) is not None
        part = lex(raw)
        chunk_segments: list[tuple[Segment, bool]] = split_raw(part) if part is not None else []
        if chunk_heredoc and chunk_segments:
            seg, seen = chunk_segments[0]
            chunk_segments[0] = (seg, seen or chunk_heredoc)
        elif chunk_heredoc:
            empty: Segment = ([], [], [])
            chunk_segments = [(empty, True)]
        found.extend(chunk_segments)
    return found


def frozen_cwd(cwd: Cwd) -> bool:
    """True when `cwd` stays frozen after an unparsed `<<` so heredoc lines cannot weaken it."""
    return not (isinstance(cwd, Place) and scratch(cwd))


def raw_scan(segments: list[tuple[Segment, bool]], cwd: Cwd, ignores: Ignores) -> tuple[Verdict, Cwd]:
    """Scan unmodified segments, freezing non-scratch `cwd` once a `<<`/`<<-` appears."""
    variables: dict[str, str | None] = {"HOME": HOME, "TMPDIR": TMPDIR}
    seen_heredoc = False
    for segment, has_heredoc in segments:
        words = segment[0]
        detail = offence(segment, [], cwd, variables, ignores)
        if detail:
            shown = " ".join(words + [">" + target for target in segment[1]])
            return Verdict("deny", MESSAGE.format(segment=shown, detail=detail)), cwd
        seen_heredoc |= has_heredoc
        if words and words[0] == "cd":
            if not (seen_heredoc and frozen_cwd(cwd)):
                cwd = change_directory(words, cwd, variables)
        elif words and all(ASSIGNMENT.match(word) for word in words):
            for word in words:
                key, value = word.split("=", 1)
                variables[key] = expand(value, variables)
    return PASS, cwd


def evaluate_raw(command: str, cwd: Cwd) -> tuple[Verdict, Cwd]:
    """Run the two-pass ignore-aware raw scan on an unmodified command."""
    segments = raw_segments_of(command)
    ignores = Ignores()
    try:
        verdict, final_cwd = raw_scan(segments, cwd, ignores)
        if ignores.pending:
            ignores.ask()
            verdict, final_cwd = raw_scan(segments, cwd, ignores)
    except NeedsCwdError:
        return needs_cwd("shell-write", command), cwd
    return verdict, final_cwd


def _closer_after(positions: list[int] | None, line_index: int, total: int) -> int:
    """First line index strictly after `line_index` in `positions`, or `total` when unclosed."""
    if not positions:
        return total
    pos = bisect_right(positions, line_index)
    return positions[pos] if pos < len(positions) else total


def _candidate_spans(
    lines: list[str],
    exact: dict[str, list[int]],
    tabbed: dict[str, list[int]],
    write_prefix: list[int],
) -> list[tuple[int, int, bool, int]]:
    """Deduplicated `(start, end, tabs, opener_line)` spans for lines mentioning `python` and `<<`."""
    total = len(lines)
    seen: set[tuple[int, int, bool]] = set()
    candidates: list[tuple[int, int, bool, int]] = []

    def add(start: int, end: int, opener: int, *, tabs: bool) -> None:
        if start < end and write_prefix[end] > write_prefix[start]:
            key = (start, end, tabs)
            if key not in seen:
                seen.add(key)
                candidates.append((start, end, tabs, opener))

    for i, line in enumerate(lines):
        if "<<" not in line or PYTHON_WORD.search(line) is None:
            continue
        cursor = i
        for match_idx, match in enumerate(CANDIDATE_HEREDOC.finditer(line)):
            tabs = match[1] == "-"
            delimiter = match[3] if match[3] is not None else match[4]
            closers = tabbed if tabs else exact
            end = _closer_after(closers.get(delimiter), i, total)
            add(i + 1, end, i, tabs=tabs)
            if match_idx > 0 and i < cursor < total:
                chain_end = _closer_after(closers.get(delimiter), cursor, total)
                add(cursor + 1, chain_end, i, tabs=tabs)
                cursor = chain_end
            else:
                cursor = end
    return candidates


def _collect_candidate_writes(
    lines: list[str], candidates: list[tuple[int, int, bool, int]]
) -> list[tuple[str, str, str]]:
    """Parse candidate `python` heredoc bodies in O(N) total lines, bottom-up then top-down."""
    total = len(lines)
    checked: set[tuple[int, int, bool]] = set()
    writes_found: list[tuple[str, str, str]] = []
    err_limit = max(2 * total, MIN_CANDIDATE_ERROR_LINES)

    def inspect(start: int, end: int, opener: int, *, tabs: bool) -> bool:
        key = (start, end, tabs)
        if key in checked:
            return False
        checked.add(key)
        body_lines = lines[start:end]
        body = "\n".join(line.lstrip("\t") for line in body_lines) if tabs else "\n".join(body_lines)
        parsed = _parse_python_writes(body)
        if parsed is None:
            return False
        shown = lines[opener].removesuffix("\r").strip()
        writes_found.extend((shown, path, detail) for path, detail in parsed)
        return True

    earliest_covered = total
    err_lines = 0
    for start, end, tabs, opener in reversed(candidates):
        if end > earliest_covered:
            continue
        if inspect(start, end, opener, tabs=tabs):
            earliest_covered = min(earliest_covered, start)
        else:
            err_lines += end - start
            if err_lines >= err_limit:
                break

    latest_covered = 0
    err_lines = 0
    for start, end, tabs, opener in candidates:
        if start < latest_covered or (start, end, tabs) in checked:
            continue
        if inspect(start, end, opener, tabs=tabs):
            latest_covered = max(latest_covered, end)
        else:
            err_lines += end - start
            if err_lines >= err_limit:
                break
    return writes_found


def candidate_python_verdict(command: str, cwd: Cwd) -> Verdict:
    """Non-destructively inspect per-line `python` heredoc bodies using strict `\\n` splitting."""
    lines = command.split("\n")
    total = len(lines)
    exact: dict[str, list[int]] = {}
    tabbed: dict[str, list[int]] = {}
    write_prefix: list[int] = [0] * (total + 1)
    for i, line in enumerate(lines):
        stripped = line.removesuffix("\r")
        exact.setdefault(stripped, []).append(i)
        tabbed.setdefault(stripped.lstrip("\t"), []).append(i)
        has_write = "open" in line or "write_text" in line or "write_bytes" in line
        write_prefix[i + 1] = write_prefix[i] + int(has_write)
    if write_prefix[total] == 0:
        return PASS
    candidates = _candidate_spans(lines, exact, tabbed, write_prefix)
    writes_found = _collect_candidate_writes(lines, candidates)
    if not writes_found:
        return PASS
    ignores = Ignores()
    try:
        for shown, path, detail in writes_found:
            if tree_write(path, cwd, {}, ignores):
                return Verdict("deny", MESSAGE.format(segment=shown, detail=detail))
        if ignores.pending:
            ignores.ask()
            for shown, path, detail in writes_found:
                if tree_write(path, cwd, {}, ignores):
                    return Verdict("deny", MESSAGE.format(segment=shown, detail=detail))
    except NeedsCwdError:
        return needs_cwd("shell-write", command)
    return PASS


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
        or "python" in keywords
        or any(t in keywords for t in INPLACE_TOOLS)
    ):
        return PASS
    cwd: Cwd = MISSING if call.cwd is None else place(call.cwd, "plain")
    extracted = extract_heredocs(command, placeholder=PLACEHOLDER)
    if extracted is not None:
        text, bodies = extracted
        segments = segments_of(text, {PLACEHOLDER.format(i): i for i in range(len(bodies))})
        return evaluate(command, segments, bodies, cwd)
    raw_verdict, raw_cwd = evaluate_raw(command, cwd)
    if raw_verdict.decision == "deny" or "<<" not in command or "python" not in keywords:
        return raw_verdict
    return strongest((raw_verdict, candidate_python_verdict(command, raw_cwd)))


def scan(segments: list[Segment], bodies: list[str], cwd: Cwd, ignores: Ignores) -> Verdict:
    """The verdict on the segments of a command, read in order from the working directory `cwd`."""
    # A variable set by a segment of its own persists; `$TMPDIR` is a scratch root.
    variables: dict[str, str | None] = {"HOME": HOME, "TMPDIR": TMPDIR}
    for segment in segments:
        words = segment[0]
        detail = offence(segment, bodies, cwd, variables, ignores)
        if detail:
            shown = " ".join(words + [">" + target for target in segment[1]])
            return Verdict("deny", MESSAGE.format(segment=shown, detail=detail))
        if words and words[0] == "cd":
            cwd = change_directory(words, cwd, variables)
        elif words and all(ASSIGNMENT.match(word) for word in words):
            for word in words:
                key, value = word.split("=", 1)
                variables[key] = expand(value, variables)
    return PASS
