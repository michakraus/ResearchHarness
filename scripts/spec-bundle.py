"""The spec bundle of a part: every text of a task file that the part's builder and critics read.

    python3 spec-bundle.py "<task file>" <part> [--out <file>] [--issues-json <file>]

A builder or a critic of the builder-critic loop reads one file, not line ranges of the task file.
The bundle holds, in this order:

1. the part's `PART` row and the `COLLISION` rows that name it, from `parts-table.awk`;
2. each section that the part's `sections` cell names, by its heading key (`§M5`, `§5V.P38b`,
   `§6`), and for a key with no heading, such as a T-number, each table row whose first cell is
   the key, under its table's header; for the key `spec`, the part's spec in the spec-delta format,
   `Evidence/<task file's name>/<part>/spec.md` beside the task file, whole, and the header names
   its directory as `$SPEC`;
3. §V and §L;
4. each section that §L's two lines **The builder also reads:** and **The critic also reads:**
   name: a key (`§6`), a heading in italics (`*Traps*`), or the preamble of a key (`the preamble
   of §10`, the text up to its first subheading). A phrase that starts with "the part's", "its",
   "the publish task" or names no key or heading refers to the cell or to another file, and adds
   nothing; "nothing more" adds nothing;
5. when `--issues-json <file>` is passed and holds open GitHub issues (from
   `gh issue list --state open --limit 1000 --json number,title,labels,body`), a compact
   `## Open issues touching these files` section listing only issues whose cited file path overlaps
   the part's `**Files**` or whose `#<number>` is named in the bundled text. When `--issues-json`
   is omitted, holds an empty list, or matches no issue, no open-issues section is emitted.

For `--issues-json`, section text is parsed with a closed Markdown grammar. Code-block stripping
runs per section chunk before extraction, removing CommonMark fenced code blocks (backtick or tilde,
up to 3 leading spaces; backtick info strings hold no backtick, tilde info strings may; closing
fences match character, length >= opening fence, up to 3 leading spaces, trailing spaces or tabs
only) and indented code blocks (leading tab or >= 4 leading spaces after a blank line, a closing
fence, or start of chunk). A `**Files**` block begins on a line anchored at `^` with an optional
list prefix (`-`, `*`, `+`, or `<n>.`) and requires `:` or `.` (`**Files.**`, `**Files:**`,
`**Files**.`, `**Files**:`) when inline text follows, or bare `**Files**` alone on its line. It ends
at a level 1-4 ATX heading (`HEADING`), a symmetric bold field label (`**Label:**`, `**Label.**`,
`**Label**:`, `**Label**.`, or `**Label** —`), or a blank line (except inside a bare `**Files**` list
when the next non-blank line is a non-label list item). Unpunctuated inline `**Files** <prose>`,
`**Files** (<repo>):`, setext headings, and blockquotes are ignored.

A section is included once, at its first place. The header gives the task file, the commit of the
task file's repository, the line range of each section, the size, and a SHA-256 of the body, so a
report can name the bundle it read. Every decision line of the part (`**Decided (…)**`) is in its
section and so in the bundle.

One line on stdout: the output path, the line count and the hash. Each name that matches nothing is
printed on stderr as `unresolved: <name>`. The exit status is 0 when every name resolves, 1 when
one does not or the part is not in the table, and 3 when this script fails. With no `--out`, the
bundle goes to stdout and the summary to stderr.
"""

import fnmatch
import hashlib
import importlib
import importlib.util
import os
import pathlib
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    import harness
    from harness import jsonio
else:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "lib"))
    harness = importlib.import_module("harness")
    jsonio = importlib.import_module("harness.jsonio")

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("spec_gate", os.path.join(HERE, "spec-gate.py"))
if _spec is None or _spec.loader is None:  # a `.py` path always has a spec with a source loader
    raise ImportError(f"no module spec for spec-gate.py in {HERE}")
spec_gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spec_gate)

HEADING = re.compile(r"^(#{1,4})\s+(.*?)\s*$")
KEY = spec_gate.HEADING
ALSO = re.compile(r"^\s*-\s*\*\*The (builder|critic) also reads:\*\*\s*(.*)$")
RELATIVE = re.compile(r"^(the part's|its|the publish task|nothing more)\b", re.I)
PREAMBLE = re.compile(r"the preamble of §([0-9A-Z](?:[0-9A-Za-z.]*[0-9A-Za-z])?)")
SECTION_KEY = re.compile(r"§([0-9A-Z](?:[0-9A-Za-z.]*[0-9A-Za-z])?)")
ITALIC = re.compile(r"\*([^*]+)\*")
# The state itself, without the narration that a state cell gathers over the builds.
STATE = re.compile(
    r"^(open|in progress|waiting for the user|merged|declined|blocked by [^—.;(]*|"
    r"PR (?:\[#\d+\]\([^)]*\)|#\d+) in review)"
)
MAX_FENCE_INDENT = 3
INDENTED_CODE_SPACES = 4
EXPECTED_POSITIONAL_ARGS = 2
FILES_HEAD = re.compile(
    r"^[ \t]*(?:(?:[-*+]|\d+\.)[ \t]+)?\*\*Files"
    r"(?:(?:[:.]\*\*|\*\*[:.])(?:[ \t]+(.*))?|\*\*[ \t]*)$"
)
FIELD_LABEL = re.compile(r"^[ \t]*(?:(?:[-*+]|\d+\.)[ \t]+)?\*\*[^*\n]+?(?:[:.]\*\*|\*\*(?:[:.]|[ \t]+—))")
LIST_ITEM = re.compile(r"^[ \t]*(?:[-*+]|\d+\.)[ \t]+")
FENCE_OPEN = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})(.*)$")
BACKTICK = re.compile(r"`([^`\n]+)`")
MD_LINK = re.compile(r"\[([^\]\n]+)\]\(([^)\s]+)\)")
ISSUE_REF = re.compile(r"(?<![A-Za-z0-9_/&.-])#([1-9][0-9]*)\b")
LINE_SUFFIX = re.compile(r"(?::\d+(?:-\d+|:\d+)?|#L\d+(?:-L?\d+)?)$")
GLOB_CHARS = frozenset("*?[")
STRIP_PUNCT = "`'\"()[]{},.;:?"


@dataclass(frozen=True)
class Issue:
    """One open GitHub issue loaded from `--issues-json`."""

    number: int
    title: str
    labels: tuple[str, ...]
    body: str


@dataclass(frozen=True)
class CliArgs:
    """Parsed command-line arguments of `spec-bundle.py`."""

    out: str | None
    issues_json: pathlib.Path | None
    positional: tuple[str, ...]


@dataclass(frozen=True)
class BundleParts:
    """Sections and rows collected by `bundle()` for `render()`."""

    lines: list[str]
    rows: list[str]
    ranges: list[tuple[int, int]]
    labels: list[str]
    sources: list[str | None]
    skipped: list[str]
    part_sections: int


def _fence_step(line: str, fence_char: str, fence_len: int) -> tuple[str, int, bool]:
    """Advance CommonMark fenced-code state by `line`: `(fence_char, fence_len, in_fence)`."""
    if fence_char:
        stripped = line.lstrip(" ")
        leading = len(line) - len(stripped)
        if (
            leading <= MAX_FENCE_INDENT
            and stripped.startswith(fence_char * fence_len)
            and not stripped.lstrip(fence_char).strip(" \t")
        ):
            return "", 0, True
        return fence_char, fence_len, True
    m = FENCE_OPEN.match(line)
    if m:
        fence, info = m.group(1), m.group(2)
        if fence[0] == "~" or "`" not in info:
            return fence[0], len(fence), True
    return "", 0, False


def strip_code_blocks(text: str) -> str:
    """Replace fenced and blank-preceded indented code blocks with blank lines."""
    out: list[str] = []
    fence_char = ""
    fence_len = 0
    in_indented = False
    prev_blank = True
    for line in text.splitlines():
        if fence_char:
            fence_char, fence_len, _ = _fence_step(line, fence_char, fence_len)
            if not fence_char:
                prev_blank = True
            out.append("")
            continue
        if not line.strip():
            in_indented = False
            prev_blank = True
            out.append("")
            continue
        if (prev_blank or in_indented) and (
            line.startswith("\t") or len(line) - len(line.lstrip(" ")) >= INDENTED_CODE_SPACES
        ):
            in_indented = True
            prev_blank = False
            out.append("")
            continue
        in_indented = False
        fence_char, fence_len, in_fence = _fence_step(line, "", 0)
        if in_fence:
            out.append("")
            continue
        prev_blank = False
        out.append(line)
    return "\n".join(out)


def normalize_path(raw: str) -> str:
    """Trim whitespace and normalize redundant `./` and `//` segments in `raw`."""
    path = raw.strip()
    if not path:
        return ""
    leading = path.startswith("/")
    trailing = path.endswith("/")
    parts = [seg for seg in path.split("/") if seg and seg != "."]
    if not parts:
        return ""
    return ("/" if leading else "") + "/".join(parts) + ("/" if trailing else "")


def _next_list_item(lines: Sequence[str], start: int) -> int | None:
    """Return the index of the next non-blank line from `start` if it starts a list item."""
    j = start
    while j < len(lines) and not lines[j].strip():
        j += 1
    if j < len(lines) and LIST_ITEM.match(lines[j]):
        return j
    return None


def extract_files(text: str) -> list[str]:
    """Extract normalized file paths, directory prefixes, and globs from `**Files**` blocks in
    code-stripped text."""
    lines = text.splitlines()
    seen: dict[str, None] = {}
    i = 0
    while i < len(lines):
        m = FILES_HEAD.match(lines[i])
        if not m:
            i += 1
            continue
        rest = (m.group(1) or "").strip()
        block_lines = [rest] if rest else []
        i += 1
        in_list = False
        if not rest:
            nxt = _next_list_item(lines, i)
            if nxt is not None:
                i = nxt
                in_list = True
        while i < len(lines):
            line = lines[i]
            if not line.strip():
                nxt = _next_list_item(lines, i) if in_list else None
                if nxt is not None:
                    i = nxt
                    continue
                break
            if HEADING.match(line) or FIELD_LABEL.match(line):
                break
            block_lines.append(line)
            i += 1
        for raw in BACKTICK.findall("\n".join(block_lines)):
            path = normalize_path(raw)
            if path:
                seen.setdefault(path, None)
    return list(seen)


def extract_issue_refs(text: str) -> set[int]:
    """Extract explicitly cited `#<number>` GitHub issue references from code-stripped text."""
    return {int(m.group(1)) for m in ISSUE_REF.finditer(text)}


def issue_cited_paths(issue: Issue) -> set[str]:
    """Extract candidate normalized file paths cited in `issue`'s title or body."""
    combined = f"{issue.title}\n{issue.body}"
    paths: set[str] = set()
    for span in BACKTICK.findall(combined):
        candidate = normalize_path(LINE_SUFFIX.sub("", span.strip()))
        if candidate:
            paths.add(candidate)
    for label, target in MD_LINK.findall(combined):
        for raw in (label, target):
            candidate = normalize_path(LINE_SUFFIX.sub("", raw.strip(STRIP_PUNCT)))
            if candidate:
                paths.add(candidate)
    for raw in combined.split():
        token = raw.strip(STRIP_PUNCT)
        candidate = normalize_path(LINE_SUFFIX.sub("", token))
        if candidate:
            paths.add(candidate)
    return paths


def _cited_dir_overlaps_glob(cited: str, part_file: str) -> bool:
    """Whether a cited directory prefix can contain paths matched by glob `part_file`."""
    if cited.startswith("/") != part_file.startswith("/"):
        return False
    cited_parts = [seg for seg in cited.strip("/").split("/") if seg and seg != "."]
    part_parts = [seg for seg in part_file.strip("/").split("/") if seg]
    if not cited_parts or not part_parts:
        return False
    dir_parts = part_parts if part_file.endswith("/") else part_parts[:-1]
    for c_seg, p_seg in zip(cited_parts, dir_parts, strict=False):
        if p_seg == "**":
            return True
        if not fnmatch.fnmatchcase(c_seg, p_seg):
            return False
    return len(cited_parts) <= len(dir_parts)


def path_overlaps(cited: str, part_file: str) -> bool:
    """Whether a cited path overlaps one normalized entry of the part's `**Files**`."""
    has_glob = any(ch in part_file for ch in GLOB_CHARS)
    if cited.endswith("/"):
        if part_file.startswith(cited):
            return True
        if has_glob and _cited_dir_overlaps_glob(cited, part_file):
            return True
    if part_file.endswith("/"):
        if has_glob:
            return fnmatch.fnmatchcase(cited, f"{part_file}*")
        return cited.startswith(part_file)
    if has_glob:
        return fnmatch.fnmatchcase(cited, part_file)
    return cited == part_file


def issue_matches_files(issue: Issue, part_files: Sequence[str]) -> bool:
    """Whether any path cited in `issue` overlaps an entry of `part_files`."""
    if not part_files:
        return False
    cited_paths = issue_cited_paths(issue)
    return any(path_overlaps(cited, pf) for cited in cited_paths for pf in part_files)


def filter_issues(
    issues: Sequence[Issue],
    part_files: Sequence[str],
    cited_numbers: set[int],
) -> list[Issue]:
    """Keep only open issues that overlap `part_files` or are explicitly cited in `cited_numbers`."""
    return [
        issue for issue in issues if issue.number in cited_numbers or issue_matches_files(issue, part_files)
    ]


def _parse_labels(raw_labels: object, where: str) -> tuple[str, ...]:
    """Parse `labels` from either `gh` object entries (`{"name": ...}`) or plain strings."""
    if not isinstance(raw_labels, list):
        raise harness.HarnessError(f"{where}: labels must be a list")
    parsed: list[str] = []
    for entry in cast("list[object]", raw_labels):
        if isinstance(entry, str):
            parsed.append(entry)
        elif isinstance(entry, dict):
            name = cast("dict[str, object]", entry).get("name")
            if not isinstance(name, str):
                raise harness.HarnessError(f"{where}: label object missing string 'name'")
            parsed.append(name)
        else:
            raise harness.HarnessError(f"{where}: label entry must be a string or object")
    return tuple(parsed)


def load_issues(path: pathlib.Path) -> list[Issue]:
    """Load and validate open GitHub issues from JSON array at `path` via `harness.jsonio`."""
    raw = str(path)
    label = repr(raw)
    try:
        items = jsonio.load(path, top=list)
    except harness.HarnessError as e:
        msg = str(e)
        for prefix in ("cannot read ", ""):
            if msg.startswith(prefix + raw):
                msg = prefix + label + msg[len(prefix) + len(raw) :]
                break
        msg = " ".join(msg.splitlines())
        raise harness.HarnessError(msg) from None
    issues: list[Issue] = []
    for idx, item in enumerate(items):
        where = f"{label}[{idx}]"
        if not isinstance(item, dict):
            raise harness.HarnessError(f"{where}: expected JSON object")
        num = item.get("number")
        title = item.get("title")
        body = item.get("body")
        raw_labels = item.get("labels", [])
        if type(num) is not int or num <= 0:
            raise harness.HarnessError(f"{where}: 'number' must be a positive integer")
        if not isinstance(title, str):
            raise harness.HarnessError(f"{where}: 'title' must be a string")
        if not isinstance(body, str):
            raise harness.HarnessError(f"{where}: 'body' must be a string")
        labels = _parse_labels(raw_labels, where)
        issues.append(Issue(number=num, title=title, labels=labels, body=body))
    return issues


def _code_span(text: str) -> str:
    """Wrap whitespace-normalized `text` in a CommonMark code span safe against backticks."""
    clean = " ".join(text.split())
    runs = [len(m.group(0)) for m in re.finditer(r"`+", clean)]
    fence = "`" * (max(runs, default=0) + 1)
    pad = " " if clean.startswith("`") or clean.endswith("`") else ""
    return f"{fence}{pad}{clean}{pad}{fence}"


def render_open_issues(matched: Sequence[Issue]) -> list[str]:
    """Render a compact Markdown section for matched open GitHub issues."""
    if not matched:
        return []
    out = ["## Open issues touching these files", ""]
    for issue in matched:
        title = " ".join(issue.title.split())
        labels = [_code_span(lbl) for lbl in issue.labels if lbl.strip()]
        if labels:
            out.append(f"- **#{issue.number}** ({', '.join(labels)}): {title}")
        else:
            out.append(f"- **#{issue.number}**: {title}")
    out.append("")
    return out


def parse_argv(argv: Sequence[str]) -> CliArgs:
    """Parse optional `--out` and `--issues-json` flags and return remaining positional args."""
    out: str | None = None
    issues_json: pathlib.Path | None = None
    positional: list[str] = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--out":
            if out is not None:
                raise ValueError("duplicate --out")
            if i + 1 >= len(argv):
                raise ValueError("--out requires a value")
            out = argv[i + 1]
            i += 2
        elif arg == "--issues-json":
            if issues_json is not None:
                raise ValueError("duplicate --issues-json")
            if i + 1 >= len(argv):
                raise ValueError("--issues-json requires a value")
            issues_json = pathlib.Path(argv[i + 1])
            i += 2
        else:
            positional.append(arg)
            i += 1
    return CliArgs(out=out, issues_json=issues_json, positional=tuple(positional))


def headings(lines: list[str]) -> list[tuple[int, int, str | None, str]]:
    """Each heading of level 2–4: (line index, level, key or None, title)."""
    out: list[tuple[int, int, str | None, str]] = []
    fence_char = ""
    fence_len = 0
    for i, line in enumerate(lines):
        fence_char, fence_len, in_fence = _fence_step(line, fence_char, fence_len)
        if in_fence:
            continue
        m = HEADING.match(line)
        if not m or len(m.group(1)) < 2:
            continue
        k = KEY.match(line)
        key = k.group(2).rstrip(".") if k else None
        title = re.sub(r"^§?[0-9A-Z][0-9A-Za-z.]*\s+·\s+", "", m.group(2))
        out.append((i, len(m.group(1)), key, title))
    return out


def span(
    heads: list[tuple[int, int, str | None, str]], j: int, n: int, *, preamble: bool = False
) -> tuple[int, int]:
    """The line range [start, end) of heading j: to the next heading of the same or a higher
    level, or, for its preamble, to its next heading of any level."""
    i, level = heads[j][0], heads[j][1]
    for k, lv, _, _ in heads[j + 1 :]:
        if preamble or lv <= level:
            return i, k
    return i, n


def by_key(heads, key):
    return next((j for j, h in enumerate(heads) if h[2] == key), None)


def by_title(heads, title):
    want = title.strip().lower()
    return next((j for j, h in enumerate(heads) if h[3].strip().lower() == want), None)


def table_rows(lines, key):
    """The rows of a table whose first cell is `key` (bold or not), each under its table's header:
    a list of (start, end) ranges, header first."""
    row = re.compile(r"^\|\s*\**" + re.escape(key) + r"\**\s*\|")
    out = []
    for i, line in enumerate(lines):
        if row.match(line):
            h = i
            while h > 0 and lines[h - 1].startswith("|"):
                h -= 1
            out.append((h, min(h + 2, i)))
            out.append((i, i + 1))
    return out


def also_reads(text):
    """The names that §L's two *also reads* lines give: ('key', k), ('preamble', k), ('title', t),
    and the phrases that name nothing, for the report."""
    names, skipped = [], []
    for line in text.split("\n"):
        m = ALSO.match(line)
        if not m:
            continue
        for phrase in re.split(r",\s*|\s+and\s+|;\s*", m.group(2).rstrip(". ")):
            phrase = re.sub(r"^and\s+", "", phrase.strip())
            if not phrase or phrase in skipped:
                continue
            if RELATIVE.match(phrase):
                skipped.append(phrase)
                continue
            found = False
            for p in PREAMBLE.findall(phrase):
                names.append(("preamble", p))
                found = True
            if not found:
                for k in SECTION_KEY.findall(phrase):
                    names.append(("key", k))
                    found = True
                for t in ITALIC.findall(phrase):
                    names.append(("title", t))
                    found = True
            if not found:
                skipped.append(phrase)
    return names, skipped


def parts_table(path: str) -> str:
    """The rows that parts-table.awk prints for the task file at `path`; a failure raises."""
    return subprocess.run(
        [shutil.which("awk") or "awk", "-f", str(pathlib.Path(HERE, "parts-table.awk")), path],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    ).stdout


def last_commit(path: str) -> str:
    """The short hash of the last commit of the file at `path`, or "" when git fails or runs longer
    than 60 s."""
    file = pathlib.Path(path).absolute()
    try:
        p = subprocess.run(
            [shutil.which("git") or "git", "log", "-1", "--format=%h", "--", file.name],
            cwd=file.parent,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        return ""
    return p.stdout.strip()


def bundle(path, part):
    lines = open(path, encoding="utf-8").read().split("\n")
    heads = headings(lines)
    rows = parts_table(cast("str", path)).splitlines()
    mine = [r for r in rows if r.split("\t")[:2] == ["PART", part]]
    if not mine:
        return None, [f"part {part} is not in the parts table"]
    collisions = [
        r for r in rows if r.startswith("COLLISION") and part in re.split(r"[\s,()]+", r.split("\t")[-1])
    ]
    row = mine[0].split("\t")
    state = STATE.match(row[5].strip())
    mine = ["\t".join(row[:5] + [state.group(1).strip() if state else row[5][:80]])]
    cell = row[3]
    unresolved: list[str] = []
    ranges: list[tuple[int, int]] = []
    labels: list[str] = []
    sources: list[str | None] = []

    def add(rng: tuple[int, int], label: str, source: str | None = None) -> None:
        if (rng, source) not in zip(ranges, sources):
            ranges.append(rng)
            labels.append(label)
            sources.append(source)

    def section(key: str, *, preamble: bool = False, label: str | None = None) -> bool:
        j = by_key(heads, key)
        if j is not None:
            add(
                span(heads, j, len(lines), preamble=preamble),
                label or ("preamble of §" if preamble else "§") + key,
            )
            return True
        rows_ = table_rows(lines, key)
        for k, rng in enumerate(rows_):
            add(rng, f"{key} ({'table header' if k % 2 == 0 else 'table row'})")
        return bool(rows_)

    keys = [k.strip().lstrip("§").split()[0] for k in cell.split(",") if k.strip()]
    for key in [k for k in keys if k not in ("V", "L")]:
        if key == "spec":
            spec = spec_gate.spec_path(path, part)
            if os.path.isfile(spec):
                add((0, len(open(spec, encoding="utf-8").read().split("\n"))), "spec", spec)
            else:
                unresolved.append(f"spec ({os.path.relpath(spec, os.path.dirname(os.path.abspath(path)))})")
            continue
        if not section(key):
            unresolved.append(f"§{key} (sections cell)")
    part_sections = len(ranges)
    # §V and §L end at their next heading: a plan can file dated handovers below §L.
    for key in ("V", "L"):
        if not section(key, preamble=True, label=f"§{key}"):
            unresolved.append(f"§{key}")
    j = by_key(heads, "L")
    names, skipped = also_reads(
        "\n".join(lines[slice(*span(heads, j, len(lines), preamble=True))]) if j is not None else ""
    )
    for kind, name in names:
        if kind == "title":
            t = by_title(heads, name)
            if t is None:
                unresolved.append(f"*{name}* (§L)")
            else:
                add(span(heads, t, len(lines)), f"*{name}*")
        elif not section(name, preamble=(kind == "preamble")):
            unresolved.append(f"§{name} (§L)")
    return (
        BundleParts(
            lines=lines,
            rows=mine + collisions,
            ranges=ranges,
            labels=labels,
            sources=sources,
            skipped=cast("list[str]", skipped),
            part_sections=part_sections,
        ),
        unresolved,
    )


def render(
    path: str,
    part: str,
    parts: BundleParts,
    *,
    issues: Sequence[Issue] = (),
) -> tuple[str, str]:
    lines = parts.lines
    rows = parts.rows
    ranges = parts.ranges
    labels = parts.labels
    sources = parts.sources
    skipped = parts.skipped
    body: list[str] = []
    part_files: list[str] = []
    seen_files: set[str] = set()
    cited_numbers: set[int] = set()
    for idx, ((start, end), label, source) in enumerate(zip(ranges, labels, sources, strict=True)):
        if source:
            body.append(f"<!-- {label}: {source} -->")
            raw_lines = pathlib.Path(source).read_text(encoding="utf-8").split("\n")[start:end]
        else:
            body.append(f"<!-- {label}: lines {start + 1}–{end} -->")
            raw_lines = lines[start:end]
        body.extend(raw_lines)
        body.append("")
        if issues:
            stripped = strip_code_blocks("\n".join(raw_lines))
            cited_numbers.update(extract_issue_refs(stripped))
            if idx < parts.part_sections:
                for pf in extract_files(stripped):
                    if pf not in seen_files:
                        seen_files.add(pf)
                        part_files.append(pf)
    if issues:
        matched = filter_issues(issues, part_files, cited_numbers)
        body.extend(render_open_issues(matched))
    text = "\n".join(body)
    digest = hashlib.sha256(text.encode()).hexdigest()[:16]
    commit = last_commit(path)
    head = [
        f"# Spec bundle — part {part}",
        "",
        f"- **Task file:** `{path}` at commit `{commit or 'unknown'}`",
        f"- **Body:** {text.count(chr(10)) + 1} lines, {len(text.split())} words, sha256 `{digest}`",
        "- **Rows:**",
        "",
        "```",
        *rows,
        "```",
        "",
        "- **Sections:** "
        + "; ".join(
            f"{l} ({src if src else f'{s + 1}–{e}'})" for (s, e), l, src in zip(ranges, labels, sources)
        ),
        *[
            f"- **$SPEC:** `{os.path.dirname(src)}`, the directory of the spec's checks"
            for src in sources
            if src
        ],
        "- **§L phrases that add nothing here:** " + ("; ".join(skipped) if skipped else "none"),
        "",
        "---",
        "",
    ]
    return "\n".join(head) + text, digest


def main(argv):
    args = parse_argv(cast("Sequence[str]", argv))
    if len(args.positional) != EXPECTED_POSITIONAL_ARGS:
        if __doc__ is None:  # the module has a docstring; `python -OO` drops it
            raise RuntimeError("spec-bundle.py has no docstring: run it without -OO")
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 3
    issues: list[Issue] = load_issues(args.issues_json) if args.issues_json is not None else []
    path, part = args.positional
    parts, unresolved = bundle(path, part)
    for name in unresolved:
        print(f"unresolved: {name}", file=sys.stderr)
    if parts is None:
        return 1
    text, digest = render(path, part, parts, issues=issues)
    lines = text.count("\n") + 1
    out = args.out
    if out:
        out_path = pathlib.Path(out).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(f"{out}\t{lines} lines\tsha256 {digest}")
    else:
        sys.stdout.write(text)
        print(f"{lines} lines\tsha256 {digest}", file=sys.stderr)
    return 1 if unresolved else 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (
        OSError,
        subprocess.SubprocessError,
        ValueError,
        IndexError,
        RuntimeError,
        harness.HarnessError,
    ) as e:  # the script's own failure, told apart from an unresolved name
        print(f"spec-bundle.py failed: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(3)
