#!/usr/bin/env python3
"""Parse KNOWN_ISSUES.md files, sync GitHub labels, and idempotently migrate issues.

    python3 scripts/migrate-known-issues.py parse (--file PATH | --tree ROOT) [--out JSON]
    python3 scripts/migrate-known-issues.py sync-labels --repo OWNER/NAME
        [--allowed-owners OWNER ...] [--profile PATH] [--apply]
    python3 scripts/migrate-known-issues.py file --repo OWNER/NAME --manifest JSON
        [--allowed-owners OWNER ...] [--profile PATH] [--apply] [--map-out JSON]

`parse` reads every KNOWN_ISSUES.md entry format used across the repositories (level-3 K/A/B/C/D
and KI headings, level-2 KI headings, and bullet-less inline-kind level-2 KI headings) with
CommonMark fence tracking so inline backtick spans never swallow later entries. It normalises each
entry's kind into the canonical GitHub label taxonomy and fails loudly on skipped non-preamble
text, unknown or missing kinds, duplicate IDs, or unclosed fences.

`sync-labels` and `file` default to dry-run and refuse any repository whose owner is outside
`--allowed-owners` (defaulting to `Profile.org` from the harness profile) before invoking `gh`.
`file` reads existing open and closed GitHub issues via `gh issue list --state all --limit 1000`
(failing loudly if the 1,000-issue ceiling is reached), skips already-migrated IDs (`[<ID>]` or
`Legacy ID: <ID>`), creates missing issues using `--body-file` in a temporary directory, truncates
titles over 200 characters on a word boundary while keeping the full lead sentence in the body,
and writes `legacy_id -> #number` to `--map-out` on `--apply`.

Exit status 0 on success, 2 on a refusal or usage error with one line on stderr.
"""

from __future__ import annotations

import argparse
import importlib
import json
import pathlib
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Sequence

    import harness
    from harness import jsonio, profile
else:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "lib"))
    harness = importlib.import_module("harness")
    jsonio = importlib.import_module("harness.jsonio")
    profile = importlib.import_module("harness.profile")

GH_TIMEOUT = 60  # seconds for each gh CLI invocation
GH_ISSUE_LIST_LIMIT = 1000
TITLE_MAX_LEN = 200
MIGRATED_LABEL = "migrated-from-known-issues"
H1_LEVEL = 1
H2_LEVEL = 2
H3_LEVEL = 3

# CommonMark opening fences: backtick fences forbid backticks in the info string; tilde fences do not.
BACKTICK_OPEN = re.compile(r"^[ \t]*(`{3,})([^`]*)$")
TILDE_OPEN = re.compile(r"^[ \t]*(~{3,})(.*)$")

# Entry heading patterns.
LEGACY_ID_PATTERN = r"(?:KI-|[A-Z]+)\d+[a-z]?"
LEGACY_ID = re.compile(LEGACY_ID_PATTERN)
HEADING_ANY = re.compile(r"^(#{1,6})[ \t]+(.+?)\s*$")
BULLET_LINE = re.compile(r"^[ \t]*[-*+][ \t]+")
LINK_DEF = re.compile(r"^\[[^\]]+\]:[ \t]+\S+")
ENTRY_H3 = re.compile(rf"^###[ \t]+(?P<id>{LEGACY_ID_PATTERN})[ \t]+·[ \t]+(?P<title>.+?)\s*$")
ENTRY_H2 = re.compile(rf"^##[ \t]+(?P<id>{LEGACY_ID_PATTERN})[ \t]+·[ \t]+(?P<rest>.+?)\s*$")
FIELD_LINE = re.compile(
    r"^-[ \t]+(?:\*\*)?(?P<key>location|problem|evidence|kind|found|fix|verified)"
    r"(?::\*\*|\*\*:|:)(?:[ \t]+(?P<val>.*))?$",
    re.IGNORECASE,
)

# Existing GitHub issue legacy-ID markers and created-issue URL number extraction.
TITLE_LEGACY_ID = re.compile(rf"\[({LEGACY_ID_PATTERN})\]")
BODY_LEGACY_ID = re.compile(rf"(?m)^Legacy ID:[ \t]*({LEGACY_ID_PATTERN})[ \t]*\r?$")
ISSUE_URL_NUMBER = re.compile(r"/issues/(\d+)\s*$")
REPO_SLUG = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?/[A-Za-z0-9._-]+")
COMMA_OUTSIDE_PARENS = re.compile(r",(?![^(]*\))")
TRAILING_PARENS = re.compile(r"\s*\([^)]*\)\s*$")

KIND_MAP: dict[str, str] = {
    "defect": "kind:defect",
    "missing test": "kind:missing-test",
    "missing-test": "kind:missing-test",
    "weak test": "kind:missing-test",
    "dead code": "kind:dead-code",
    "dead-code": "kind:dead-code",
    "docs": "kind:docs",
    "documentation": "kind:docs",
    "upstream": "kind:upstream",
    "upstream behaviour": "kind:upstream",
    "upstream behavior": "kind:upstream",
    "not verified": "kind:not-verified",
    "not-verified": "kind:not-verified",
    "found late": "kind:found-late",
    "found-late": "kind:found-late",
}


@dataclass(frozen=True, slots=True)
class LabelSpec:
    """One GitHub label definition for `sync-labels`."""

    name: str
    color: str
    description: str


LABELS: tuple[LabelSpec, ...] = (
    LabelSpec("kind:defect", "d73a4a", "Known defect or incorrect behaviour"),
    LabelSpec("kind:missing-test", "fbca04", "Missing or weak test coverage"),
    LabelSpec("kind:dead-code", "cfd3d7", "Unused or unreachable code"),
    LabelSpec("kind:docs", "0075ca", "Documentation or comment issue"),
    LabelSpec("kind:upstream", "5319e7", "Upstream dependency or toolchain issue"),
    LabelSpec("kind:not-verified", "d4c5f9", "Recorded claim not yet verified"),
    LabelSpec("kind:found-late", "e99695", "Defect found outside the original scope"),
    LabelSpec(MIGRATED_LABEL, "ededed", "Migrated from KNOWN_ISSUES.md"),
)


@dataclass(frozen=True, slots=True)
class IssueEntry:
    """One parsed or manifest entry ready for JSON export or GitHub issue filing."""

    id: str
    title: str
    location: str
    evidence: str
    kind: str
    labels: tuple[str, ...]
    found: str
    raw: str
    verified: str = ""
    problem: str = ""
    fix: str = ""
    section: str = ""
    source: str = ""
    repo: str = ""

    def to_dict(self) -> dict[str, object]:
        """JSON-serialisable dictionary with the canonical fields."""
        record: dict[str, object] = {
            "id": self.id,
            "title": self.title,
            "location": self.location,
            "evidence": self.evidence,
            "kind": self.kind,
            "labels": list(self.labels),
            "found": self.found,
            "verified": self.verified,
            "raw": self.raw,
        }
        if self.problem:
            record["problem"] = self.problem
        if self.fix:
            record["fix"] = self.fix
        if self.section:
            record["section"] = self.section
        if self.source:
            record["source"] = self.source
        if self.repo:
            record["repo"] = self.repo
        return record


@dataclass(frozen=True, slots=True)
class ExistingIssue:
    """One existing GitHub issue returned by `gh issue list`."""

    number: int
    title: str
    body: str


@dataclass(frozen=True, slots=True)
class RepoTarget:
    """A validated `<owner>/<name>` GitHub repository target."""

    owner: str
    name: str

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.name}"


def try_normalize_kind(raw_kind: str) -> tuple[str, ...] | None:
    """Normalise a raw `kind` string into canonical GitHub labels, or None if invalid."""
    text = raw_kind.strip()
    if not text:
        return None
    parts = [p.strip() for p in COMMA_OUTSIDE_PARENS.split(text)]
    labels: list[str] = []
    for part in parts:
        cleaned = TRAILING_PARENS.sub("", part).strip().lower()
        mapped = KIND_MAP.get(cleaned)
        if mapped is None:
            return None
        labels.append(mapped)
    return tuple(dict.fromkeys(labels))


def normalize_kind(raw_kind: str, where: str) -> tuple[str, ...]:
    """Normalise `raw_kind` into canonical GitHub labels, or raise `HarnessError`."""
    result = try_normalize_kind(raw_kind)
    if result is None:
        raise harness.HarnessError(f"{where}: unknown kind {raw_kind!r}")
    return result


def fence_mask(lines: Sequence[str], where: str) -> list[bool]:
    """Return a boolean per line indicating whether it is a CommonMark fence delimiter or inside a
    fenced code block. Inline backtick spans (whose remainder holds a backtick) do not open a
    fence. Raises `HarnessError` if a fence is left unclosed at EOF."""
    mask: list[bool] = []
    open_char: str | None = None
    open_len = 0
    open_line = 0
    for idx, line in enumerate(lines, 1):
        if open_char is None:
            m_bt = BACKTICK_OPEN.match(line)
            if m_bt is not None:
                open_char = "`"
                open_len = len(m_bt.group(1))
                open_line = idx
                mask.append(True)
                continue
            m_ti = TILDE_OPEN.match(line)
            if m_ti is not None:
                open_char = "~"
                open_len = len(m_ti.group(1))
                open_line = idx
                mask.append(True)
                continue
            mask.append(False)
        else:
            mask.append(True)
            close_pat = rf"^[ \t]*{re.escape(open_char)}{{{open_len},}}[ \t]*$"
            if re.match(close_pat, line) is not None:
                open_char = None
                open_len = 0
                open_line = 0
    if open_char is not None:
        raise harness.HarnessError(f"{where}: line {open_line}: unclosed fenced code block")
    return mask


@dataclass(frozen=True, slots=True)
class HeadingInfo:
    """Classification of a Markdown heading outside a code fence."""

    kind: str  # "preamble", "group", or "entry"
    entry_id: str = ""
    title: str = ""
    inline_kind: str = ""


def classify_heading(line: str, lineno: int, where: str) -> HeadingInfo:
    """Classify a heading line outside fences, or fail loudly on an unrecognised heading."""
    m = HEADING_ANY.match(line)
    if m is None:
        raise harness.HarnessError(f"{where}: line {lineno}: expected heading, got {line!r}")
    level = len(m.group(1))
    if level == H1_LEVEL:
        return HeadingInfo(kind="preamble", title=m.group(2).strip())
    if level == H2_LEVEL:
        m2 = ENTRY_H2.match(line)
        if m2 is not None:
            rest = m2.group("rest").strip()
            if " · " in rest:
                maybe_kind, _, maybe_title = rest.partition(" · ")
                normalize_kind(maybe_kind, f"{where}: line {lineno}")
                return HeadingInfo(
                    kind="entry",
                    entry_id=m2.group("id"),
                    title=maybe_title.strip(),
                    inline_kind=maybe_kind.strip(),
                )
            return HeadingInfo(kind="entry", entry_id=m2.group("id"), title=rest)
        return HeadingInfo(kind="group", title=m.group(2).strip())
    if level == H3_LEVEL:
        m3 = ENTRY_H3.match(line)
        if m3 is not None:
            return HeadingInfo(kind="entry", entry_id=m3.group("id"), title=m3.group("title").strip())
    raise harness.HarnessError(f"{where}: line {lineno}: unrecognised heading {line!r}")


@dataclass(frozen=True, slots=True)
class EntryContext:
    """Surrounding context for one parsed entry."""

    section: str
    where: str
    source: str
    repo: str


def _clean_field_lines(raw_lines: Sequence[str]) -> str:
    """Normalise indentation of continuation lines in a bullet field while preserving code blocks."""
    if not raw_lines:
        return ""
    first = raw_lines[0].strip()
    rest = [ln[2:] if ln.startswith("  ") else ln.rstrip() for ln in raw_lines[1:]]
    if not first:
        return "\n".join(rest).strip()
    return "\n".join([first, *rest]).strip()


def _collect_entry_fields(
    header: HeadingInfo,
    body_lines: Sequence[tuple[int, str, bool]],
    where: str,
) -> tuple[dict[str, list[str]], list[str]]:
    """Collect bullet field lines and inline-kind prose lines from an entry body."""
    fields: dict[str, list[str]] = {}
    current_key: str | None = None
    prose_lines: list[str] = []

    for lineno, line, in_fence in body_lines:
        if in_fence:
            if current_key is not None:
                fields[current_key].append(line)
            elif header.inline_kind:
                prose_lines.append(line)
            else:
                raise harness.HarnessError(
                    f"{where}: line {lineno}: fenced block outside a field in entry {header.entry_id}"
                )
            continue
        mf = FIELD_LINE.match(line)
        if mf is not None:
            key = mf.group("key").lower()
            current_key = key
            fields.setdefault(key, []).append(mf.group("val") or "")
            continue
        if not line.strip():
            if current_key is not None:
                fields[current_key].append("")
            elif header.inline_kind and prose_lines:
                prose_lines.append("")
            continue
        if current_key is not None and line[:1] in (" ", "\t"):
            fields[current_key].append(line)
            continue
        if header.inline_kind and current_key is None:
            prose_lines.append(line)
            continue
        raise harness.HarnessError(
            f"{where}: line {lineno}: skipped text in entry {header.entry_id}: {line!r}"
        )
    return fields, prose_lines


def _parse_entry_body(
    header: HeadingInfo,
    body_lines: Sequence[tuple[int, str, bool]],
    raw_text: str,
    ctx: EntryContext,
) -> IssueEntry:
    """Parse the body lines of one entry into an `IssueEntry`."""
    fields, prose_lines = _collect_entry_fields(header, body_lines, ctx.where)
    cleaned = {k: _clean_field_lines(v) for k, v in fields.items()}
    raw_kind = cleaned.get("kind") or header.inline_kind
    if not raw_kind:
        raise harness.HarnessError(f"{ctx.where}: entry {header.entry_id} has no `kind` field")
    labels = normalize_kind(raw_kind, f"{ctx.where} ({header.entry_id})")
    evidence = cleaned.get("evidence", "")
    if not evidence and prose_lines:
        evidence = "\n".join(prose_lines).strip()
    return IssueEntry(
        id=header.entry_id,
        title=header.title,
        location=cleaned.get("location", ""),
        evidence=evidence,
        kind=raw_kind,
        labels=labels,
        found=cleaned.get("found", ""),
        raw=raw_text,
        verified=cleaned.get("verified", ""),
        problem=cleaned.get("problem", ""),
        fix=cleaned.get("fix", ""),
        section=ctx.section,
        source=ctx.source,
        repo=ctx.repo,
    )


def _check_preamble(
    start: int,
    stop: int,
    lines: Sequence[str],
    mask: Sequence[bool],
    where: str,
) -> None:
    """Refuse bullet items or fenced code blocks under an `# H1` preamble heading."""
    for k in range(start + 1, stop):
        if mask[k]:
            raise harness.HarnessError(f"{where}: line {k + 1}: fenced block inside preamble is not allowed")
        if BULLET_LINE.match(lines[k]) is not None:
            raise harness.HarnessError(
                f"{where}: line {k + 1}: unheaded bullet inside preamble: {lines[k]!r}"
            )


def _check_group_intro(
    non_blank: Sequence[tuple[int, str]],
    next_info: HeadingInfo | None,
    group_title: str,
    where: str,
) -> None:
    """Allow plain introductory prose under a `## ` group heading only when followed by an entry
    and containing no bullet items; refuse orphan text or unheaded bullet entries loudly."""
    if not non_blank:
        return
    if next_info is None or next_info.kind != "entry":
        lineno, text = non_blank[0]
        raise harness.HarnessError(
            f"{where}: line {lineno}: skipped non-preamble text under group {group_title!r}: {text!r}"
        )
    for lineno, text in non_blank:
        if BULLET_LINE.match(text) is not None:
            raise harness.HarnessError(
                f"{where}: line {lineno}: unheaded bullet under group {group_title!r}: {text!r}"
            )


def _trim_trailing_link_defs(lines: Sequence[str], mask: Sequence[bool]) -> int:
    """Return the effective end index excluding trailing blank lines and Markdown link reference
    definitions (`[label]: url`) outside fences at the end of the document."""
    end = len(lines)
    while end > 0 and not mask[end - 1]:
        line = lines[end - 1]
        if not line.strip() or LINK_DEF.match(line) is not None:
            end -= 1
        else:
            break
    return end


def parse_markdown(text: str, where: str, source: str = "", repo: str = "") -> list[IssueEntry]:
    """Parse one `KNOWN_ISSUES.md` document into `IssueEntry` records."""
    if "\r\n" in text:
        text = text.replace("\r\n", "\n")
    if "\r" in text:
        raise harness.HarnessError(f"{where}: unsupported lone CR line ending")
    lines = text.split("\n")
    mask = fence_mask(lines, where)
    doc_end = _trim_trailing_link_defs(lines, mask)

    # Locate all headings outside fences.
    headings = [
        (idx, classify_heading(lines[idx], idx + 1, where))
        for idx in range(doc_end)
        if not mask[idx] and HEADING_ANY.match(lines[idx]) is not None
    ]

    first_heading = headings[0][0] if headings else doc_end
    for idx in range(first_heading):
        if lines[idx].strip():
            raise harness.HarnessError(
                f"{where}: line {idx + 1}: skipped non-preamble text before first heading: {lines[idx]!r}"
            )

    entries: list[IssueEntry] = []
    seen_ids: set[str] = set()
    section = ""

    for pos, (start, info) in enumerate(headings):
        stop = headings[pos + 1][0] if pos + 1 < len(headings) else doc_end
        next_info = headings[pos + 1][1] if pos + 1 < len(headings) else None
        if info.kind == "preamble":
            _check_preamble(start, stop, lines, mask, where)
            continue
        if info.kind == "group":
            section = info.title
            non_blank = [(k + 1, lines[k]) for k in range(start + 1, stop) if lines[k].strip()]
            _check_group_intro(non_blank, next_info, info.title, where)
            continue
        if info.entry_id in seen_ids:
            raise harness.HarnessError(f"{where}: line {start + 1}: duplicate entry ID {info.entry_id!r}")
        seen_ids.add(info.entry_id)
        body_lines = [(k + 1, lines[k], mask[k]) for k in range(start + 1, stop)]
        raw_text = "\n".join(lines[start:stop]).rstrip()
        ctx = EntryContext(section=section, where=where, source=source, repo=repo)
        entries.append(_parse_entry_body(info, body_lines, raw_text, ctx))
    return entries


def parse_file(path: pathlib.Path, source: str = "", repo: str = "") -> list[IssueEntry]:
    """Read and parse a single `KNOWN_ISSUES.md` file."""
    if not path.is_file():
        raise harness.HarnessError(f"cannot read {path}: not a regular file")
    try:
        text = path.read_bytes().decode("utf-8")
    except OSError as e:
        raise harness.HarnessError(f"cannot read {path}: {e.strerror}") from None
    except UnicodeDecodeError as e:
        raise harness.HarnessError(f"{path} is not UTF-8: {e.reason} at byte {e.start}") from None
    return parse_markdown(text, str(path), source=source or str(path), repo=repo or path.parent.name)


def parse_tree(root: pathlib.Path) -> list[IssueEntry]:
    """Walk `root` for every `KNOWN_ISSUES.md` outside hidden directories and parse all entries."""
    if not root.is_dir():
        raise harness.HarnessError(f"cannot scan {root}: not a directory")
    paths = sorted(
        p
        for p in root.rglob("KNOWN_ISSUES.md")
        if p.is_file() and not any(part.startswith(".") for part in p.relative_to(root).parts)
    )
    entries: list[IssueEntry] = []
    for path in paths:
        rel = path.relative_to(root).as_posix()
        entries.extend(parse_file(path, source=rel, repo=path.parent.name))
    return entries


def parse_repo(repo_arg: str) -> RepoTarget:
    """Validate `--repo <owner>/<name>` and return a `RepoTarget`."""
    if REPO_SLUG.fullmatch(repo_arg) is None:
        raise harness.HarnessError(f"invalid --repo {repo_arg!r}: expected OWNER/NAME")
    owner, name = repo_arg.split("/", 1)
    if name in (".", ".."):
        raise harness.HarnessError(f"invalid --repo {repo_arg!r}: repository name {name!r} is reserved")
    return RepoTarget(owner=owner, name=name)


def resolve_allowed_owners(given: Sequence[str] | None, profile_path: str | None) -> tuple[str, ...]:
    """Resolve the allowed GitHub owners from `--allowed-owners` or `Profile.org`."""
    if given is not None:
        owners: list[str] = []
        for item in given:
            for part in item.split(","):
                stripped = part.strip()
                if not stripped:
                    raise harness.HarnessError("--allowed-owners contains an empty owner name")
                owners.append(stripped)
        if not owners:
            raise harness.HarnessError("--allowed-owners must name at least one owner")
        return tuple(dict.fromkeys(owners))
    loaded = profile.load(profile_path)
    return loaded.org


def check_owner_allowed(target: RepoTarget, allowed: Sequence[str]) -> None:
    """Refuse any repository whose owner is outside `allowed` (case-insensitive)."""
    allowed_fold = {owner.casefold() for owner in allowed}
    if target.owner.casefold() not in allowed_fold:
        names = ", ".join(allowed)
        raise harness.HarnessError(
            f"refused repository {target.full_name!r}: owner {target.owner!r} is not in allowed owners "
            f"[{names}]"
        )


def run_gh(args: Sequence[str]) -> str:
    """Run `gh` with `args` and return stdout, or raise `HarnessError` on failure."""
    cmd = ["gh", *args]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=GH_TIMEOUT)
    except OSError as e:
        raise harness.HarnessError(f"cannot start gh: {e.strerror}") from None
    except subprocess.TimeoutExpired:
        raise harness.HarnessError(f"`{' '.join(cmd)}` timed out after {GH_TIMEOUT} s") from None
    if proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip() or f"exit {proc.returncode}"
        raise harness.HarnessError(f"`{' '.join(cmd)}` failed (exit {proc.returncode}): {detail}")
    return proc.stdout


def list_existing_issues(target: RepoTarget) -> list[ExistingIssue]:
    """Fetch all open and closed issues for `target` via `gh issue list` and decode via `jsonio`."""
    raw = run_gh(
        [
            "issue",
            "list",
            "--repo",
            target.full_name,
            "--state",
            "all",
            "--limit",
            str(GH_ISSUE_LIST_LIMIT),
            "--json",
            "number,title,body",
        ]
    )
    items = jsonio.loads(raw, where=f"gh issue list ({target.full_name})", top=list)
    if len(items) >= GH_ISSUE_LIST_LIMIT:
        raise harness.HarnessError(
            f"gh issue list ({target.full_name}) returned {len(items)} issues, reaching the "
            f"--limit {GH_ISSUE_LIST_LIMIT} ceiling; deduplication may be incomplete"
        )
    issues: list[ExistingIssue] = []
    for item in items:
        if not isinstance(item, dict):
            raise harness.HarnessError(f"gh issue list ({target.full_name}): expected JSON object element")
        num = item.get("number")
        title = item.get("title")
        body = item.get("body")
        if type(num) is not int or not isinstance(title, str) or not isinstance(body, str):
            raise harness.HarnessError(
                f"gh issue list ({target.full_name}): issue record missing int number or str title/body"
            )
        issues.append(ExistingIssue(number=num, title=title, body=body))
    return issues


def index_existing_legacy_ids(issues: Sequence[ExistingIssue]) -> dict[str, int]:
    """Map every legacy ID found in existing issue titles (`[<ID>]`) or bodies (`Legacy ID: <ID>`)
    to its GitHub issue number."""
    found: dict[str, int] = {}
    for issue in issues:
        for match in TITLE_LEGACY_ID.finditer(issue.title):
            found.setdefault(match.group(1), issue.number)
        for match in BODY_LEGACY_ID.finditer(issue.body):
            found.setdefault(match.group(1), issue.number)
    return found


def format_title(entry_id: str, problem: str, limit: int = TITLE_MAX_LEN) -> tuple[str, bool]:
    """Build `[<ID>] <problem>`, truncating cleanly on a word boundary with `…` if above `limit`."""
    lead = " ".join(problem.split())
    prefix = f"[{entry_id}] "
    full = f"{prefix}{lead}"
    if len(full) <= limit:
        return full, False
    budget = limit - 1
    if len(prefix) >= budget:
        return full[:budget] + "…", True
    if full[budget].isspace():
        return full[:budget].rstrip() + "…", True
    cut = full.rfind(" ", len(prefix), budget)
    if cut > len(prefix):
        return full[:cut].rstrip() + "…", True
    return full[:budget].rstrip() + "…", True


def format_body(entry: IssueEntry) -> str:
    """Build the structured GitHub issue body containing Legacy ID, full lead, location, evidence,
    found, and verified."""
    lead = " ".join(entry.title.split())
    lines = [
        f"Legacy ID: {entry.id}",
        "",
        f"**Problem:** {lead}",
        "",
        f"- **Location:** {entry.location or '—'}",
        f"- **Found:** {entry.found or '—'}",
        f"- **Verified:** {entry.verified or '—'}",
        f"- **Kind:** {entry.kind}",
    ]
    if entry.section:
        lines.append(f"- **Section:** {entry.section}")
    if entry.problem:
        lines.extend(["", "### Details", "", entry.problem])
    lines.extend(["", "### Evidence", "", entry.evidence or "—"])
    if entry.fix:
        lines.extend(["", "### Suggested fix", "", entry.fix])
    return "\n".join(lines).rstrip() + "\n"


def _str_field(obj: dict[str, object], key: str, where: str, *, required: bool = False) -> str:
    """Extract a string field from a decoded manifest object."""
    if key not in obj or obj[key] is None:
        if required:
            raise harness.HarnessError(f"{where}: missing required string field {key!r}")
        return ""
    val = obj[key]
    if not isinstance(val, str):
        raise harness.HarnessError(f"{where}: field {key!r} is not a string")
    return val


def load_manifest(path: pathlib.Path) -> list[IssueEntry]:
    """Load a JSON manifest array via `harness.jsonio` into `IssueEntry` dataclasses."""
    if not path.is_file():
        raise harness.HarnessError(f"cannot read {path}: not a regular file")
    try:
        raw = path.read_bytes().decode("utf-8")
    except OSError as e:
        raise harness.HarnessError(f"cannot read {path}: {e.strerror}") from None
    except UnicodeDecodeError as e:
        raise harness.HarnessError(f"{path} is not UTF-8: {e.reason} at byte {e.start}") from None
    items = jsonio.loads(raw, where=str(path), top=list)
    entries: list[IssueEntry] = []
    seen: set[str] = set()
    for idx, item in enumerate(items, 1):
        where = f"{path}[{idx}]"
        if not isinstance(item, dict):
            raise harness.HarnessError(f"{where}: expected JSON object")
        obj = cast("dict[str, object]", item)
        entry_id = _str_field(obj, "id", where, required=True)
        if LEGACY_ID.fullmatch(entry_id) is None:
            raise harness.HarnessError(
                f"{where}: invalid entry id {entry_id!r}: expected legacy ID such as K1 or KI-1"
            )
        if entry_id in seen:
            raise harness.HarnessError(f"{where}: duplicate entry id {entry_id!r} in manifest")
        seen.add(entry_id)
        title = _str_field(obj, "title", where, required=True).strip()
        raw_kind = _str_field(obj, "kind", where, required=True).strip()
        labels = normalize_kind(raw_kind, f"{where} ({entry_id})")
        entries.append(
            IssueEntry(
                id=entry_id,
                title=title,
                location=_str_field(obj, "location", where),
                evidence=_str_field(obj, "evidence", where),
                kind=raw_kind,
                labels=labels,
                found=_str_field(obj, "found", where),
                raw=_str_field(obj, "raw", where),
                verified=_str_field(obj, "verified", where),
                problem=_str_field(obj, "problem", where),
                fix=_str_field(obj, "fix", where),
                section=_str_field(obj, "section", where),
                source=_str_field(obj, "source", where),
                repo=_str_field(obj, "repo", where),
            )
        )
    return entries


def cmd_parse(args: argparse.Namespace) -> int:
    """Execute the `parse` subcommand."""
    file_arg: str | None = args.file
    tree_arg: str | None = args.tree
    out_arg: str | None = args.out
    entries = parse_file(pathlib.Path(file_arg)) if file_arg else parse_tree(pathlib.Path(tree_arg or ""))
    payload = json.dumps([e.to_dict() for e in entries], indent=2, ensure_ascii=False) + "\n"
    if out_arg:
        out_path = pathlib.Path(out_arg)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload, encoding="utf-8")
    else:
        sys.stdout.write(payload)
    return 0


def cmd_sync_labels(args: argparse.Namespace) -> int:
    """Execute the `sync-labels` subcommand."""
    target = parse_repo(cast("str", args.repo))
    allowed = resolve_allowed_owners(
        cast("list[str] | None", args.allowed_owners),
        cast("str | None", args.profile),
    )
    check_owner_allowed(target, allowed)
    apply_changes = bool(args.apply)
    for spec in LABELS:
        if not apply_changes:
            print(f"dry-run: would sync label {spec.name} ({spec.color}) on {target.full_name}")
            continue
        run_gh(
            [
                "label",
                "create",
                spec.name,
                "--repo",
                target.full_name,
                "--color",
                spec.color,
                "--description",
                spec.description,
                "--force",
            ]
        )
        print(f"synced label {spec.name} on {target.full_name}")
    return 0


def create_github_issue(target: RepoTarget, entry: IssueEntry) -> int:
    """Create one GitHub issue via `gh issue create --body-file` in a temp directory."""
    title, _ = format_title(entry.id, entry.title)
    body = format_body(entry)
    labels = [*entry.labels, MIGRATED_LABEL]
    with tempfile.TemporaryDirectory(prefix="migrate-known-issues-") as tmp:
        body_path = pathlib.Path(tmp) / "body.md"
        body_path.write_text(body, encoding="utf-8")
        cmd = [
            "issue",
            "create",
            "--repo",
            target.full_name,
            "--title",
            title,
            "--body-file",
            str(body_path),
        ]
        for label in labels:
            cmd.extend(["--label", label])
        stdout = run_gh(cmd)
    match = ISSUE_URL_NUMBER.search(stdout)
    if match is None:
        raise harness.HarnessError(
            f"gh issue create for {entry.id} returned unexpected output: {stdout.strip()!r}"
        )
    return int(match.group(1))


def cmd_file(args: argparse.Namespace) -> int:
    """Execute the `file` subcommand."""
    target = parse_repo(cast("str", args.repo))
    allowed = resolve_allowed_owners(
        cast("list[str] | None", args.allowed_owners),
        cast("str | None", args.profile),
    )
    check_owner_allowed(target, allowed)
    entries = load_manifest(pathlib.Path(cast("str", args.manifest)))
    existing = index_existing_legacy_ids(list_existing_issues(target))
    apply_changes = bool(args.apply)
    map_out_arg = cast("str | None", args.map_out)

    mapping: dict[str, str] = {}
    for entry in entries:
        if entry.id in existing:
            num = existing[entry.id]
            mapping[entry.id] = f"#{num}"
            print(f"skip {entry.id}: already migrated as #{num}")
            continue
        title, _ = format_title(entry.id, entry.title)
        if not apply_changes:
            print(f"dry-run: would create {title} [{', '.join([*entry.labels, MIGRATED_LABEL])}]")
            continue
        num = create_github_issue(target, entry)
        existing[entry.id] = num
        mapping[entry.id] = f"#{num}"
        print(f"created {entry.id}: #{num}")

    if apply_changes and map_out_arg:
        map_path = pathlib.Path(map_out_arg)
        map_path.parent.mkdir(parents=True, exist_ok=True)
        map_path.write_text(json.dumps(mapping, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    ap = argparse.ArgumentParser(
        prog="migrate-known-issues.py",
        description="Parse KNOWN_ISSUES.md files, sync GitHub labels, and migrate issues idempotently.",
    )
    sub = ap.add_subparsers(dest="subcommand", required=True)

    p_parse = sub.add_parser("parse", help="parse one KNOWN_ISSUES.md file or a tree into JSON")
    src = p_parse.add_mutually_exclusive_group(required=True)
    src.add_argument("--file", metavar="PATH", help="parse one KNOWN_ISSUES.md file")
    src.add_argument("--tree", metavar="ROOT", help="parse all KNOWN_ISSUES.md files under ROOT")
    p_parse.add_argument("--out", metavar="JSON", help="write JSON output to this file instead of stdout")
    p_parse.set_defaults(handler=cmd_parse)

    p_sync = sub.add_parser("sync-labels", help="sync the canonical kind:* and migration labels")
    p_sync.add_argument("--repo", required=True, metavar="OWNER/NAME", help="target GitHub repository")
    p_sync.add_argument(
        "--allowed-owners",
        nargs="+",
        metavar="OWNER",
        help="allowed GitHub owners (defaults to Profile.org from the harness profile)",
    )
    p_sync.add_argument("--profile", metavar="PATH", help="path to harness profile.toml")
    p_sync.add_argument("--apply", action="store_true", help="apply changes via gh (default: dry-run)")
    p_sync.set_defaults(handler=cmd_sync_labels)

    p_file = sub.add_parser("file", help="idempotently file missing manifest entries as GitHub issues")
    p_file.add_argument("--repo", required=True, metavar="OWNER/NAME", help="target GitHub repository")
    p_file.add_argument("--manifest", required=True, metavar="JSON", help="JSON manifest of entries")
    p_file.add_argument(
        "--allowed-owners",
        nargs="+",
        metavar="OWNER",
        help="allowed GitHub owners (defaults to Profile.org from the harness profile)",
    )
    p_file.add_argument("--profile", metavar="PATH", help="path to harness profile.toml")
    p_file.add_argument(
        "--apply", action="store_true", help="create missing issues via gh (default: dry-run)"
    )
    p_file.add_argument("--map-out", metavar="JSON", help="write legacy_id -> #number map JSON on --apply")
    p_file.set_defaults(handler=cmd_file)

    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point: catches `HarnessError` and exits 2 with one line on stderr."""
    ap = build_parser()
    args = ap.parse_args(argv)
    try:
        return cast("int", args.handler(args))
    except harness.HarnessError as e:
        print(f"migrate-known-issues: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
