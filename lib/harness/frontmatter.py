"""The strict frontmatter parser of the agents' and skills' Markdown files.

The frontmatter is the block between a `---` on line 1 and the next `---` line. It holds eleven
keys (KEYS), each once, in one of two forms:

    key: value          a value plain or in double quotes, `\\\\` and `\\"` the only escapes
    key:                a block list of plain strings, one `  - item` line each, at least one
      - item

`tools` and `skills` take a block list, and every other key a value. `true` and `false` are
booleans for `disable-model-invocation` only, which takes no other value; every other value is a
string. Spaces at the edges of a value or an item are dropped, and a tab there is an error,
except inside double quotes. Anything else — a flow list, a block scalar, a continuation line,
a comment, an anchor or an alias, a duplicate or an unknown key, a control character up to the
closing `---` (C0 U+0000–U+001F except tab, a CR included; DEL U+007F; C1 U+0080–U+009F; LS
U+2028 and PS U+2029) — is an error that names the file and the line, and `harness` exits 2.
YAML would accept most of these and convert types on its own; this parser accepts only what the
sources write.

`parse_file`, the reader of a source, also checks two values against the neutral vocabulary that
each adapter maps to its frontend: `model` is a tier of TIERS, and each `tools` item is a tool of
TOOLS or a Kaimon tool `mcp/kaimon/<tool>`, one tool, no wildcard. In a SKILL.md it also checks
the `description`: at most 1,024 characters, and no `<` or `>`. Any other value exits 2, naming
the file.
"""

import pathlib
import re
from typing import Any

from . import HarnessError

KEYS = {
    "name",
    "description",
    "model",
    "tools",
    "skills",
    "effort",
    "isolation",
    "disable-model-invocation",
    "omitClaudeMd",
    "permissionMode",
    "cacheTtl",
}
BOOLEAN = "disable-model-invocation"
LISTS = {"tools", "skills"}

KEY_LINE = re.compile(r"([A-Za-z][A-Za-z0-9-]*):(.*)")
ITEM_LINE = re.compile(r"  - (.*)")
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\N{LINE SEPARATOR}\N{PARAGRAPH SEPARATOR}]")

# The neutral vocabulary of the sources: the tiers of `model`, and the tools of `tools`. A Kaimon
# tool is MCP followed by the name of one tool.
TIERS = ("large", "medium", "small")
TOOLS = ("read", "edit", "write", "grep", "glob", "shell", "agent", "web_search", "web_fetch")
MCP = "mcp/kaimon/"
MCP_TOOL = re.compile(r"mcp/kaimon/[A-Za-z0-9_]+")

# The longest `description` of a skill, in characters.
DESCRIPTION_MAX = 1024


class Frontmatter:
    """The parsed frontmatter of one file: `meta` maps a key to its value, `lines` to its raw
    line, and `body` is the text after the closing `---` line."""

    def __init__(self, meta: dict[str, Any], lines: dict[str, str], body: str) -> None:
        self.meta, self.lines, self.body = meta, lines, body


def scalar(text, where):
    """The value of a plain or double-quoted scalar; `where` prefixes every error."""
    if text.startswith('"'):
        out, i = [], 1
        while i < len(text):
            c = text[i]
            if c == '"':
                if text[i + 1 :]:
                    raise HarnessError(f"{where}: text after the closing quote")
                return "".join(out)
            if c == "\\":
                if text[i + 1 : i + 2] not in ("\\", '"'):
                    raise HarnessError(f'{where}: an escape other than \\\\ and \\"')
                out.append(text[i + 1])
                i += 2
                continue
            out.append(c)
            i += 1
        raise HarnessError(f"{where}: an unterminated quote")
    if text[:1] == "\t" or text[-1:] == "\t":
        raise HarnessError(f'{where}: a tab at the edge of a plain value; quote it with "')
    first = text[:1]
    if first in "[{":
        raise HarnessError(f"{where}: a flow list or mapping; write a block list")
    if first in "|>":
        raise HarnessError(f"{where}: a block scalar")
    if first in "&*":
        raise HarnessError(f"{where}: an anchor or an alias")
    if first in "!'%@`#":
        raise HarnessError(f'{where}: a value that starts with {first!r}; quote it with "')
    if " #" in text:
        raise HarnessError(f"{where}: a plain value that holds ' #'; quote it with \"")
    if ": " in text or text.endswith(":"):
        raise HarnessError(f"{where}: a plain value that holds ':'; quote it with \"")
    return text


def parse(text: str, path: str | pathlib.Path) -> Frontmatter:
    """The `Frontmatter` of `text`, read from `path`, which every error names."""
    lines = text.split("\n")
    for number, line in enumerate(lines, 1):
        control = CONTROL.search(line)
        if control:
            c = control.group()
            raise HarnessError(f"{path}:{number}: a control character {c!r} (U+{ord(c):04X})")
        if line == "---" and number > 1:
            break
    else:
        number = None
    if lines[0] != "---":
        raise HarnessError(f"{path}:1: the frontmatter does not open on line 1")
    if number is None:
        raise HarnessError(f"{path}:1: the frontmatter does not close with a `---` line")
    if number == len(lines):
        raise HarnessError(f"{path}:{number}: no newline after the closing `---`")
    meta, raw, open_list, list_line = {}, {}, None, 0
    for n, line in enumerate(lines[1 : number - 1], 2):
        where = f"{path}:{n}"
        item = ITEM_LINE.fullmatch(line)
        if item:
            if open_list is None:
                raise HarnessError(f"{where}: a list item with no `key:` before it")
            value = item.group(1).strip(" ")
            if value == "":
                raise HarnessError(f"{where}: an empty list item")
            if value.startswith('"'):
                raise HarnessError(f"{where}: a list item is a plain string")
            meta[open_list].append(scalar(value, where))
            continue
        if open_list is not None and line[:1] in (" ", "\t"):
            raise HarnessError(f"{where}: not a `  - item` line")
        if open_list is not None and not meta[open_list]:
            raise HarnessError(f"{path}:{list_line}: a `key:` with no list item after it")
        open_list = None
        if line.lstrip(" ").startswith("#"):
            raise HarnessError(f"{where}: a comment line")
        if line[:1] in (" ", "\t"):
            raise HarnessError(f"{where}: a continuation line")
        m = KEY_LINE.fullmatch(line)
        if not m:
            raise HarnessError(f"{where}: not a `key: value` line")
        key, rest = m.group(1), m.group(2)
        if key not in KEYS:
            raise HarnessError(f"{where}: the key {key!r} is not one of {', '.join(sorted(KEYS))}")
        if key in meta:
            raise HarnessError(f"{where}: a duplicate key {key!r}")
        raw[key] = line
        if rest.strip(" ") == "":
            if key == BOOLEAN:
                raise HarnessError(f"{where}: {BOOLEAN} is true or false")
            if key not in LISTS:
                raise HarnessError(f"{where}: {key} takes a value, not a block list")
            meta[key], open_list, list_line = [], key, n
            continue
        if key in LISTS:
            raise HarnessError(f"{where}: {key} takes a block list of `  - item` lines")
        if not rest.startswith(" "):
            raise HarnessError(f"{where}: no space after the colon")
        value = scalar(rest.strip(" "), where)
        if key == BOOLEAN:
            if rest.strip(" ") not in ("true", "false"):
                raise HarnessError(f"{where}: {BOOLEAN} is true or false")
            value = rest.strip(" ") == "true"
        meta[key] = value
    if open_list is not None and not meta[open_list]:
        raise HarnessError(f"{path}:{list_line}: a `key:` with no list item after it")
    return Frontmatter(meta, raw, "\n".join(lines[number:]))


def check_values(meta, path):
    """Exit 2, naming `path`, on a `model` that is not a tier of TIERS, and on a `tools` item that is
    neither a tool of TOOLS nor `mcp/kaimon/<tool>`."""
    if "model" in meta and meta["model"] not in TIERS:
        raise HarnessError(
            f"{path}: the model {meta['model']!r} is not a tier; a `model:` is {', '.join(TIERS)}"
        )
    for tool in meta.get("tools", []):
        if tool not in TOOLS and not MCP_TOOL.fullmatch(tool):
            raise HarnessError(
                f"{path}: the tool {tool!r} is not a neutral tool; a `tools:` item is "
                f"{', '.join(TOOLS)} or {MCP}<tool>"
            )


def check_skill(meta, path):
    """Exit 2, naming `path`, on a skill's `description` of more than DESCRIPTION_MAX characters or
    with a `<` or a `>`."""
    description = meta.get("description", "")
    if len(description) > DESCRIPTION_MAX:
        raise HarnessError(
            f"{path}: the description has {len(description):,} characters; a skill's "
            f"description has at most {DESCRIPTION_MAX:,} characters"
        )
    if "<" in description or ">" in description:
        raise HarnessError(
            f"{path}: the description holds a `<` or a `>`; a skill's description holds no `<` or `>`"
        )


def parse_file(path: str | pathlib.Path, data: bytes | None = None) -> Frontmatter:
    """The `Frontmatter` of the file at `path`, read with its line endings unchanged, or of `data`,
    its bytes, when given; its values checked by `check_values`, and by `check_skill` in a
    SKILL.md."""
    data = pathlib.Path(path).read_bytes() if data is None else data
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        line = data[: e.start].count(b"\n") + 1
        raise HarnessError(f"{path}:{line}: not UTF-8") from None
    fm = parse(text, path)
    check_values(fm.meta, path)
    if pathlib.Path(path).name == "SKILL.md":
        check_skill(fm.meta, path)
    return fm
