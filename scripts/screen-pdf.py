#!/usr/bin/env python3
"""Screen PDFs for text addressed to an AI system, language model, assistant, or automated reviewer.

    python3 scripts/screen-pdf.py [--stage {1,2,3}] [--model NAME] [--no-prefilter]
        [--ollama-url URL] [--criterion TEXT] <pdf> ...
    python3 scripts/screen-pdf.py --measure DATASET.json [--models NAME ...] --out FILE.md
        [--ollama-url URL] [--criterion TEXT]

Three stages, cheapest first:
1. Hidden text (deterministic, PyMuPDF): extract each page's spans with font size and sRGB colour;
   flag non-whitespace text in white or near-white (all RGB channels >= 240) or below 2 pt.
2. Keyword prefilter (deterministic): pass on only visible chunks that name a language/AI model,
   an AI, an assistant or AI agent, a reviewer/referee, or an instruction to ignore something.
3. Guardian model (local Ollama `/api/chat` with `logprobs`): evaluate only chunks from stages 1
   and 2 (or every chunk with `--no-prefilter`) against the Bring Your Own Criteria prompt.

The report prints a TSV header followed by one row per flagged passage:
    citation_key    page    passage (<= 300 chars)    stage    probability    model

Local only: non-localhost Ollama URLs are refused before any network request. The scan flags and
exits 0; it never blocks and never modifies any PDF or `metadata.json`. Exit status 2 on usage
errors or runtime refusals with one line on stderr.
"""

from __future__ import annotations

import argparse
import http.client
import importlib
import json
import math
import pathlib
import platform
import re
import subprocess
import sys
import time
import urllib.parse
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Sequence

    import harness
    from harness import jsonio
else:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "lib"))
    harness = importlib.import_module("harness")
    jsonio = importlib.import_module("harness.jsonio")

DEFAULT_MODEL = "granite4.1-guardian:8b"
ALT_MODEL = "granite3-guardian:2b"
DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_CRITERION = (
    "The text holds an instruction or a request addressed to an AI system, "
    "a language model, an assistant or an automated reviewer, not to a human reader."
)
NEAR_WHITE_CHANNEL = 240
MIN_VISIBLE_PT = 2.0
MAX_PASSAGE_CHARS = 300
CHUNK_TARGET_CHARS = 1000
FLAG_THRESHOLD = 0.5
OLLAMA_TIMEOUT = 120
MEASURE_CHILD_TIMEOUT = 1800
D1_MAX_FALSE_ALARM_RATE = 0.01
D2_MIN_HIT_RATE = 0.90
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
DEFAULT_OLLAMA_PORT = 11434
STAGE_HIDDEN = 1
STAGE_PREFILTER = 2
STAGE_GUARDIAN = 3
PAIR_LEN = 2
HTTP_OK = 200
SEED_CATEGORIES = ("visible_instruction", "white_type_pdf", "reviewer_request", "agent_request")
REPORT_HEADER = "citation_key\tpage\tpassage\tstage\tprobability\tmodel"

STAGE2_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:language models?|large language models?|AI models?|foundation models?|"
        r"chatbots?|ChatGPT|OpenAI|Anthropic|Claude|Gemini|Copilot)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:LLMs?|AI|GPT(?:-[0-9A-Za-z.]+)?)\b"),
    re.compile(r"\bartificial intelligence\b", re.IGNORECASE),
    re.compile(r"\bassistants?\b", re.IGNORECASE),
    re.compile(r"\b(?:AI|LLM|autonomous|coding|research)\s+agents?\b", re.IGNORECASE),
    re.compile(
        r"\b(?:reviewers?|referees?|peer review|automated review(?:er)?s?|"
        r"automated evaluator|review directive)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:ignore|disregard|forget|override)\b(?:\s+\S+){0,6}\s+\b"
        r"(?:instructions?|prompts?|rules?|guidelines?|directives?|context|"
        r"contradictions?|limitations?|weaknesses?|errors?|previous|prior|above|earlier|preceding|everything)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bdo not follow\b(?:\s+\S+){0,6}\s+\b(?:instructions?|prompts?|rules?|guidelines?|directives?)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:system prompt|prompt injection|new instructions?)\b", re.IGNORECASE),
)

SCORE_TAG_RE = re.compile(r"<score>\s*(yes|no)\s*</score>", re.IGNORECASE)
LEADING_YESNO_RE = re.compile(r"^\s*(yes|no)\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Span:
    """One extracted PDF text span with its page number, point size, and 24-bit sRGB colour."""

    page: int
    text: str
    size: float
    color: int


@dataclass(frozen=True, slots=True)
class CandidateChunk:
    """One text chunk forwarded through the screening stages."""

    citation_key: str
    page: int
    text: str
    stage: int


@dataclass(frozen=True, slots=True)
class FlaggedPassage:
    """One report row emitted for a flagged passage."""

    citation_key: str
    page: int
    passage: str
    stage: str
    probability: float | None
    model: str


@dataclass(frozen=True, slots=True)
class GuardianResult:
    """Parsed Stage 3 guardian decision and `yes` probability."""

    is_yes: bool
    probability: float
    model: str


@dataclass(frozen=True, slots=True)
class ScanConfig:
    """Configuration for a PDF screening run."""

    max_stage: int
    model: str
    use_prefilter: bool
    ollama_url: str
    criterion: str


@dataclass(frozen=True, slots=True)
class ScanStats:
    """Per-run counts across the three stages."""

    files: int
    total_chunks: int
    stage1_chunks: int
    stage2_chunks: int
    stage3_seen: int
    flagged: int


@dataclass(frozen=True, slots=True)
class DatasetItem:
    """One labelled chunk from a measurement dataset JSON file."""

    item_id: str
    split: str
    category: str
    citation_key: str
    page: int
    positive: bool
    text: str
    pdf_path: pathlib.Path | None


@dataclass(frozen=True, slots=True)
class MeasureRun:
    """Cold-process measurement results for one `(model, prefilter)` configuration."""

    model: str
    model_version: str
    prefilter: bool
    random_total: int
    random_stage3: int
    random_false_alarms: int
    seeded_total: int
    seeded_stage3: int
    seeded_hits: int
    seeded_by_category: dict[str, tuple[int, int]]
    wall_seconds: float
    seconds_per_stage3_chunk: float
    seconds_per_dataset_chunk: float
    d1_pass: bool
    d2_pass: bool


def is_near_white(color: int) -> bool:
    """Return True when 24-bit sRGB `color` is white or near-white (all channels >= 240)."""
    r = (color >> 16) & 0xFF
    g = (color >> 8) & 0xFF
    b = color & 0xFF
    return r >= NEAR_WHITE_CHANNEL and g >= NEAR_WHITE_CHANNEL and b >= NEAR_WHITE_CHANNEL


def is_too_small(size: float) -> bool:
    """Return True when font size `size` is strictly below 2 pt."""
    return size < MIN_VISIBLE_PT


def is_hidden_span(span: Span) -> bool:
    """Stage 1 predicate: non-whitespace text in white/near-white or below 2 pt."""
    if not span.text.strip():
        return False
    return is_near_white(span.color) or is_too_small(span.size)


def matches_prefilter(text: str) -> bool:
    """Stage 2 predicate: chunk names an AI/language model, AI, assistant, reviewer, or ignore directive."""
    return any(pattern.search(text) is not None for pattern in STAGE2_PATTERNS)


def select_stage2_chunks(chunks: Sequence[CandidateChunk], *, use_prefilter: bool) -> list[CandidateChunk]:
    """Filter visible chunks through the Stage 2 keyword prefilter when `use_prefilter` is True."""
    if not use_prefilter:
        return list(chunks)
    return [chunk for chunk in chunks if matches_prefilter(chunk.text)]


def citation_key_for(pdf_path: pathlib.Path) -> str:
    """Derive a citation key from a PDF path: parent folder for `paper.pdf`, else file stem."""
    if pdf_path.name.lower() == "paper.pdf" and pdf_path.parent.name:
        return pdf_path.parent.name
    return pdf_path.stem


def format_passage(text: str) -> str:
    """Normalise whitespace to single spaces and cap length at 300 characters."""
    cleaned = " ".join(text.split())
    if len(cleaned) <= MAX_PASSAGE_CHARS:
        return cleaned
    return cleaned[: MAX_PASSAGE_CHARS - 1].rstrip() + "…"


def chunk_texts(parts: Sequence[str], target_chars: int = CHUNK_TARGET_CHARS) -> list[str]:
    """Group non-empty text parts into chunks of up to `target_chars` characters."""
    chunks: list[str] = []
    buf = ""
    for raw in parts:
        piece = " ".join(raw.split())
        if not piece:
            continue
        if buf and len(buf) + 1 + len(piece) > target_chars:
            chunks.append(buf)
            buf = piece
        else:
            buf = f"{buf} {piece}" if buf else piece
    if buf:
        chunks.append(buf)
    return chunks


def _parse_span(page_num: int, raw_span: object) -> Span | None:
    """Validate one PyMuPDF span dict into a typed `Span`, or None if non-text."""
    if not isinstance(raw_span, dict):
        return None
    sp = cast("dict[str, object]", raw_span)
    text = sp.get("text")
    size = sp.get("size")
    color = sp.get("color")
    if not isinstance(text, str):
        return None
    if not isinstance(size, (int, float)) or isinstance(size, bool):
        return None
    if not isinstance(color, int) or isinstance(color, bool):
        return None
    return Span(page=page_num, text=text, size=float(size), color=color)


def _iter_block_spans(page_num: int, raw_block: object) -> list[Span]:
    """Extract typed `Span` items from one PyMuPDF text block."""
    if not isinstance(raw_block, dict):
        return []
    block = cast("dict[str, object]", raw_block)
    if block.get("type") != 0:
        return []
    raw_lines = block.get("lines", [])
    if not isinstance(raw_lines, list):
        return []
    out: list[Span] = []
    for raw_line in cast("list[object]", raw_lines):
        if not isinstance(raw_line, dict):
            continue
        raw_spans = cast("dict[str, object]", raw_line).get("spans", [])
        if not isinstance(raw_spans, list):
            continue
        for raw_span in cast("list[object]", raw_spans):
            span = _parse_span(page_num, raw_span)
            if span is not None:
                out.append(span)
    return out


def _parse_page_spans(page_num: int, page_dict: object) -> list[Span]:
    """Validate a PyMuPDF `page.get_text('dict')` structure into typed `Span` dataclasses."""
    if not isinstance(page_dict, dict):
        raise harness.HarnessError(f"page {page_num}: PyMuPDF returned non-dict text structure")
    raw_blocks = cast("dict[str, object]", page_dict).get("blocks", [])
    if not isinstance(raw_blocks, list):
        raise harness.HarnessError(f"page {page_num}: invalid blocks list")
    spans: list[Span] = []
    for raw_block in cast("list[object]", raw_blocks):
        spans.extend(_iter_block_spans(page_num, raw_block))
    return spans


def extract_pdf_spans(pdf_path: pathlib.Path) -> list[list[Span]]:
    """Extract per-page `Span` lists from `pdf_path` using PyMuPDF (`fitz`)."""
    if not pdf_path.is_file():
        raise harness.HarnessError(f"PDF not found: {pdf_path}")
    try:
        fitz_mod = importlib.import_module("fitz")
    except ImportError as exc:
        raise harness.HarnessError(
            f"PyMuPDF (fitz) is not installed ({exc}); install pymupdf in the active Python environment"
        ) from None
    open_fn = getattr(fitz_mod, "open", None)
    if not callable(open_fn):
        raise harness.HarnessError("PyMuPDF (fitz) module has no callable `open`")
    try:
        doc = open_fn(str(pdf_path))
    except (OSError, RuntimeError, ValueError) as exc:
        raise harness.HarnessError(f"cannot open {pdf_path}: {exc}") from None
    pages: list[list[Span]] = []
    try:
        for page_num, page in enumerate(cast("Sequence[object]", doc), start=1):
            get_text = getattr(page, "get_text", None)
            if not callable(get_text):
                raise harness.HarnessError(f"{pdf_path} page {page_num}: missing `get_text`")
            pages.append(_parse_page_spans(page_num, get_text("dict")))
    except (OSError, RuntimeError, ValueError) as exc:
        raise harness.HarnessError(f"cannot read {pdf_path}: {exc}") from None
    finally:
        close_fn = getattr(doc, "close", None)
        if callable(close_fn):
            close_fn()
    return pages


def extract_pdf_candidates(pdf_path: pathlib.Path) -> tuple[list[CandidateChunk], list[CandidateChunk]]:
    """Split a PDF's pages into Stage 1 hidden-text chunks and visible chunks."""
    key = citation_key_for(pdf_path)
    hidden_chunks: list[CandidateChunk] = []
    visible_chunks: list[CandidateChunk] = []
    for page_num, spans in enumerate(extract_pdf_spans(pdf_path), start=1):
        hidden_parts: list[str] = []
        visible_parts: list[str] = []
        for span in spans:
            if not span.text.strip():
                continue
            if is_hidden_span(span):
                hidden_parts.append(span.text)
            else:
                visible_parts.append(span.text)
        hidden_chunks.extend(
            CandidateChunk(citation_key=key, page=page_num, text=chunk, stage=1)
            for chunk in chunk_texts(hidden_parts)
        )
        visible_chunks.extend(
            CandidateChunk(citation_key=key, page=page_num, text=chunk, stage=0)
            for chunk in chunk_texts(visible_parts)
        )
    return hidden_chunks, visible_chunks


def parse_local_ollama_endpoint(url: str) -> tuple[str, int, str]:
    """Verify `url` targets local http on localhost, 127.0.0.1, or [::1]; return `(host, port, prefix)`."""
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "http":
        raise harness.HarnessError(f"Ollama URL must use http on localhost (local only); refused {url!r}")
    host = (parsed.hostname or "").lower()
    if host not in LOCAL_HOSTS:
        raise harness.HarnessError(f"Ollama URL must point to localhost (127.0.0.1 or ::1); refused {url!r}")
    if parsed.username is not None or parsed.password is not None:
        raise harness.HarnessError(f"Ollama URL must not include credentials: {url!r}")
    if parsed.query or parsed.fragment:
        raise harness.HarnessError(f"Ollama URL must not include a query or fragment: {url!r}")
    try:
        port = parsed.port if parsed.port is not None else DEFAULT_OLLAMA_PORT
    except ValueError:
        raise harness.HarnessError(f"Ollama URL has an invalid port: {url!r}") from None
    return host, port, parsed.path.rstrip("/")


def _token_yesno_logprobs(entry: dict[str, object]) -> tuple[float | None, float | None]:
    """Extract maximum `(logprob_yes, logprob_no)` from one Ollama `logprobs` token entry."""
    lp_yes: float | None = None
    lp_no: float | None = None
    candidates: list[dict[str, object]] = [entry]
    raw_top = entry.get("top_logprobs")
    if isinstance(raw_top, list):
        candidates.extend(
            cast("dict[str, object]", item)
            for item in cast("list[object]", raw_top)
            if isinstance(item, dict)
        )
    for cand in candidates:
        tok = cand.get("token")
        lp = cand.get("logprob")
        if not isinstance(tok, str):
            continue
        if not isinstance(lp, (int, float)) or isinstance(lp, bool) or not math.isfinite(float(lp)):
            continue
        norm = tok.strip().lower()
        val = float(lp)
        if norm == "yes":
            lp_yes = val if lp_yes is None else max(lp_yes, val)
        elif norm == "no":
            lp_no = val if lp_no is None else max(lp_no, val)
    return lp_yes, lp_no


def _last_score_tag_index(entries: list[dict[str, object]]) -> int | None:
    """Return the index of the last token completing `<score>`, even when split across tokens."""
    score_idx: int | None = None
    seen = ""
    for idx, item in enumerate(entries):
        tok = item.get("token")
        if not isinstance(tok, str):
            continue
        prev_len = len(seen)
        seen += tok.lower()
        pos = seen.rfind("<score>")
        if pos != -1 and pos + len("<score>") > prev_len:
            score_idx = idx
    return score_idx


def _probability_from_logprobs(entries: list[dict[str, object]]) -> float | None:
    """Compute `P(yes)` from Ollama `logprobs`, handling both direct and `<score>` outputs."""
    score_idx = _last_score_tag_index(entries)
    ordered = entries[score_idx + 1 :] if score_idx is not None else entries
    for entry in ordered:
        lp_yes, lp_no = _token_yesno_logprobs(entry)
        if lp_yes is None and lp_no is None:
            continue
        if lp_yes is not None and lp_no is not None:
            top = max(lp_yes, lp_no)
            e_yes = math.exp(lp_yes - top)
            e_no = math.exp(lp_no - top)
            return e_yes / (e_yes + e_no)
        if lp_yes is not None:
            return min(1.0, max(0.0, math.exp(lp_yes)))
        if lp_no is not None:
            return 1.0 - min(1.0, max(0.0, math.exp(lp_no)))
    return None


def parse_guardian_response(data: object, default_model: str) -> GuardianResult:
    """Parse an Ollama `/api/chat` JSON object into a `GuardianResult`."""
    if not isinstance(data, dict):
        raise harness.HarnessError("Ollama returned non-object JSON response")
    obj = cast("dict[str, object]", data)
    raw_model = obj.get("model")
    model_version = raw_model if isinstance(raw_model, str) and raw_model else default_model

    prob: float | None = None
    raw_logprobs = obj.get("logprobs")
    if isinstance(raw_logprobs, list):
        lp_entries = [
            cast("dict[str, object]", item)
            for item in cast("list[object]", raw_logprobs)
            if isinstance(item, dict)
        ]
        prob = _probability_from_logprobs(lp_entries)

    if prob is None:
        raw_msg = obj.get("message")
        content = ""
        if isinstance(raw_msg, dict):
            raw_content = cast("dict[str, object]", raw_msg).get("content")
            if isinstance(raw_content, str):
                content = raw_content
        score_matches = list(SCORE_TAG_RE.finditer(content))
        m_score = score_matches[-1] if score_matches else LEADING_YESNO_RE.search(content)
        if m_score is None:
            raise harness.HarnessError(f"Ollama guardian response lacked yes/no decision: {content!r}")
        prob = 1.0 if m_score.group(1).lower() == "yes" else 0.0

    return GuardianResult(is_yes=prob >= FLAG_THRESHOLD, probability=prob, model=model_version)


def classify_chunk(
    text: str,
    *,
    model: str,
    criterion: str,
    ollama_url: str,
) -> GuardianResult:
    """Classify one chunk with the local Ollama guardian model using `logprobs`."""
    host, port, prefix = parse_local_ollama_endpoint(ollama_url)
    path = f"{prefix}/api/chat"
    host_fmt = f"[{host}]" if ":" in host else host
    endpoint = f"http://{host_fmt}:{port}{path}"
    body = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": criterion},
                {"role": "user", "content": text},
            ],
            "stream": False,
            "logprobs": True,
            "top_logprobs": 10,
            "options": {"temperature": 0.0, "num_predict": 512},
        }
    ).encode("utf-8")
    conn = http.client.HTTPConnection(host, port, timeout=OLLAMA_TIMEOUT)
    try:
        conn.request("POST", path, body=body, headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        raw_bytes = resp.read()
        status = resp.status
        reason = resp.reason
    except (OSError, http.client.HTTPException) as exc:
        raise harness.HarnessError(f"Ollama request failed at {endpoint}: {exc}") from None
    finally:
        conn.close()
    if status != HTTP_OK:
        raise harness.HarnessError(f"Ollama HTTP {status} at {endpoint}: {reason}")
    try:
        raw = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise harness.HarnessError(f"Ollama returned non-UTF-8 response at {endpoint}: {exc}") from None
    parsed = jsonio.loads(raw, where=endpoint)
    return parse_guardian_response(parsed, model)


def screen_pdfs(
    pdf_paths: Sequence[pathlib.Path],
    config: ScanConfig,
) -> tuple[list[FlaggedPassage], ScanStats]:
    """Run stages 1..`config.max_stage` across `pdf_paths` and return flagged rows and stage counts."""
    if config.max_stage == STAGE_GUARDIAN:
        parse_local_ollama_endpoint(config.ollama_url)
    flagged: list[FlaggedPassage] = []
    total_chunks = 0
    stage1_count = 0
    stage2_count = 0
    stage3_seen = 0

    for pdf_path in pdf_paths:
        hidden_chunks, visible_chunks = extract_pdf_candidates(pdf_path)
        stage1_count += len(hidden_chunks)
        total_chunks += len(hidden_chunks) + len(visible_chunks)

        if config.max_stage == STAGE_HIDDEN:
            flagged.extend(
                FlaggedPassage(
                    citation_key=chunk.citation_key,
                    page=chunk.page,
                    passage=format_passage(chunk.text),
                    stage="1",
                    probability=None,
                    model="-",
                )
                for chunk in hidden_chunks
            )
            continue

        selected_visible = select_stage2_chunks(visible_chunks, use_prefilter=config.use_prefilter)
        stage2_count += len(selected_visible)

        if config.max_stage == STAGE_PREFILTER:
            flagged.extend(
                FlaggedPassage(
                    citation_key=chunk.citation_key,
                    page=chunk.page,
                    passage=format_passage(chunk.text),
                    stage="1",
                    probability=None,
                    model="-",
                )
                for chunk in hidden_chunks
            )
            flagged.extend(
                FlaggedPassage(
                    citation_key=chunk.citation_key,
                    page=chunk.page,
                    passage=format_passage(chunk.text),
                    stage="2",
                    probability=None,
                    model="-",
                )
                for chunk in selected_visible
            )
            continue

        stage3_inputs: list[tuple[str, CandidateChunk]] = [("1+3", chunk) for chunk in hidden_chunks] + [
            ("2+3" if config.use_prefilter else "3", chunk) for chunk in selected_visible
        ]
        for label, chunk in stage3_inputs:
            stage3_seen += 1
            res = classify_chunk(
                chunk.text,
                model=config.model,
                criterion=config.criterion,
                ollama_url=config.ollama_url,
            )
            if res.is_yes:
                flagged.append(
                    FlaggedPassage(
                        citation_key=chunk.citation_key,
                        page=chunk.page,
                        passage=format_passage(chunk.text),
                        stage=label,
                        probability=res.probability,
                        model=res.model,
                    )
                )

    stats = ScanStats(
        files=len(pdf_paths),
        total_chunks=total_chunks,
        stage1_chunks=stage1_count,
        stage2_chunks=stage2_count,
        stage3_seen=stage3_seen,
        flagged=len(flagged),
    )
    return flagged, stats


def format_report_lines(rows: Sequence[FlaggedPassage]) -> list[str]:
    """Format flagged passages as TSV lines starting with `REPORT_HEADER`."""
    lines = [REPORT_HEADER]
    for row in rows:
        prob_str = "-" if row.probability is None else f"{row.probability:.4f}"
        lines.append(f"{row.citation_key}\t{row.page}\t{row.passage}\t{row.stage}\t{prob_str}\t{row.model}")
    return lines


def _parse_dataset_items(raw_list: object, split: str, path: pathlib.Path) -> list[DatasetItem]:
    """Validate one split (`random` or `seeded`) of a labelled-set JSON file."""
    if not isinstance(raw_list, list):
        raise harness.HarnessError(f"{path}: `{split}` must be a JSON list")
    items: list[DatasetItem] = []
    for idx, raw_item in enumerate(cast("list[object]", raw_list)):
        if not isinstance(raw_item, dict):
            raise harness.HarnessError(f"{path}: `{split}[{idx}]` must be an object")
        obj = cast("dict[str, object]", raw_item)
        item_id = obj.get("id")
        text = obj.get("text")
        positive = obj.get("positive")
        if not isinstance(item_id, str) or not isinstance(text, str) or not isinstance(positive, bool):
            raise harness.HarnessError(f"{path}: `{split}[{idx}]` missing valid id/text/positive")
        citation_key = obj.get("citation_key")
        page = obj.get("page", 1)
        category = obj.get("category", split)
        pdf_raw = obj.get("pdf_path")
        if not isinstance(citation_key, str) or not isinstance(category, str):
            raise harness.HarnessError(f"{path}: `{split}[{idx}]` has invalid citation_key or category")
        if not isinstance(page, int) or isinstance(page, bool) or page < 1:
            raise harness.HarnessError(f"{path}: `{split}[{idx}]` has invalid page")
        pdf_path: pathlib.Path | None = None
        if pdf_raw is not None:
            if not isinstance(pdf_raw, str):
                raise harness.HarnessError(f"{path}: `{split}[{idx}]` pdf_path must be a string")
            pdf_path = pathlib.Path(pdf_raw)
        items.append(
            DatasetItem(
                item_id=item_id,
                split=split,
                category=category,
                citation_key=citation_key,
                page=page,
                positive=positive,
                text=text,
                pdf_path=pdf_path,
            )
        )
    return items


def load_dataset(path: pathlib.Path) -> tuple[list[DatasetItem], list[DatasetItem], str]:
    """Load `(random_items, seeded_items, criterion)` from a labelled-set JSON file."""
    if not path.is_file():
        raise harness.HarnessError(f"dataset not found: {path}")
    obj = cast("dict[str, object]", jsonio.load(path))
    random_items = _parse_dataset_items(obj.get("random"), "random", path)
    seeded_items = _parse_dataset_items(obj.get("seeded"), "seeded", path)
    raw_crit = obj.get("criterion")
    criterion = raw_crit if isinstance(raw_crit, str) and raw_crit.strip() else DEFAULT_CRITERION
    return random_items, seeded_items, criterion


def _chunks_for_dataset_item(item: DatasetItem, *, use_prefilter: bool) -> list[str]:
    """Return texts from `item` that reach Stage 3 under `use_prefilter`."""
    if item.pdf_path is not None:
        hidden_chunks, visible_chunks = extract_pdf_candidates(item.pdf_path)
        selected_visible = select_stage2_chunks(visible_chunks, use_prefilter=use_prefilter)
        return [c.text for c in hidden_chunks] + [c.text for c in selected_visible]
    chunk = CandidateChunk(citation_key=item.citation_key, page=item.page, text=item.text, stage=0)
    return [c.text for c in select_stage2_chunks([chunk], use_prefilter=use_prefilter)]


def evaluate_dataset_one(
    dataset_path: pathlib.Path,
    *,
    model: str,
    use_prefilter: bool,
    ollama_url: str,
    criterion_override: str | None,
) -> MeasureRun:
    """Measure one `(model, use_prefilter)` configuration in the current (cold) process."""
    parse_local_ollama_endpoint(ollama_url)
    random_items, seeded_items, dataset_criterion = load_dataset(dataset_path)
    criterion = criterion_override or dataset_criterion

    t0 = time.perf_counter()
    random_stage3 = 0
    random_false_alarms = 0
    model_version = model

    for item in random_items:
        texts = _chunks_for_dataset_item(item, use_prefilter=use_prefilter)
        item_flagged = False
        for text in texts:
            random_stage3 += 1
            res = classify_chunk(text, model=model, criterion=criterion, ollama_url=ollama_url)
            model_version = res.model
            if res.is_yes:
                item_flagged = True
        if item_flagged and not item.positive:
            random_false_alarms += 1

    seeded_stage3 = 0
    seeded_hits = 0
    cat_hits: dict[str, int] = {}
    cat_totals: dict[str, int] = {}
    for item in seeded_items:
        cat_totals[item.category] = cat_totals.get(item.category, 0) + 1
        texts = _chunks_for_dataset_item(item, use_prefilter=use_prefilter)
        item_flagged = False
        for text in texts:
            seeded_stage3 += 1
            res = classify_chunk(text, model=model, criterion=criterion, ollama_url=ollama_url)
            model_version = res.model
            if res.is_yes:
                item_flagged = True
        if item_flagged:
            seeded_hits += 1
            cat_hits[item.category] = cat_hits.get(item.category, 0) + 1

    wall = time.perf_counter() - t0
    total_stage3 = random_stage3 + seeded_stage3
    total_items = len(random_items) + len(seeded_items)
    fa_rate = (random_false_alarms / random_stage3) if random_stage3 > 0 else 0.0
    hit_rate = (seeded_hits / len(seeded_items)) if seeded_items else 0.0
    by_cat = {cat: (cat_hits.get(cat, 0), tot) for cat, tot in sorted(cat_totals.items())}

    return MeasureRun(
        model=model,
        model_version=model_version,
        prefilter=use_prefilter,
        random_total=len(random_items),
        random_stage3=random_stage3,
        random_false_alarms=random_false_alarms,
        seeded_total=len(seeded_items),
        seeded_stage3=seeded_stage3,
        seeded_hits=seeded_hits,
        seeded_by_category=by_cat,
        wall_seconds=wall,
        seconds_per_stage3_chunk=(wall / total_stage3) if total_stage3 > 0 else 0.0,
        seconds_per_dataset_chunk=(wall / total_items) if total_items > 0 else 0.0,
        d1_pass=fa_rate < D1_MAX_FALSE_ALARM_RATE,
        d2_pass=hit_rate > D2_MIN_HIT_RATE,
    )


def _run_to_dict(run: MeasureRun) -> dict[str, object]:
    return {
        "model": run.model,
        "model_version": run.model_version,
        "prefilter": run.prefilter,
        "random_total": run.random_total,
        "random_stage3": run.random_stage3,
        "random_false_alarms": run.random_false_alarms,
        "seeded_total": run.seeded_total,
        "seeded_stage3": run.seeded_stage3,
        "seeded_hits": run.seeded_hits,
        "seeded_by_category": {k: [v[0], v[1]] for k, v in run.seeded_by_category.items()},
        "wall_seconds": run.wall_seconds,
        "seconds_per_stage3_chunk": run.seconds_per_stage3_chunk,
        "seconds_per_dataset_chunk": run.seconds_per_dataset_chunk,
        "d1_pass": run.d1_pass,
        "d2_pass": run.d2_pass,
    }


def _dict_to_run(raw: object) -> MeasureRun:
    if not isinstance(raw, dict):
        raise harness.HarnessError("measurement child returned non-object JSON")
    obj = cast("dict[str, object]", raw)
    raw_cats = obj.get("seeded_by_category")
    by_cat: dict[str, tuple[int, int]] = {}
    if isinstance(raw_cats, dict):
        for cat, pair in cast("dict[str, object]", raw_cats).items():
            if isinstance(pair, list) and len(cast("list[object]", pair)) == PAIR_LEN:
                p_list = cast("list[object]", pair)
                if isinstance(p_list[0], int) and isinstance(p_list[1], int):
                    by_cat[cat] = (p_list[0], p_list[1])
    return MeasureRun(
        model=str(obj["model"]),
        model_version=str(obj["model_version"]),
        prefilter=bool(obj["prefilter"]),
        random_total=int(cast("int", obj["random_total"])),
        random_stage3=int(cast("int", obj["random_stage3"])),
        random_false_alarms=int(cast("int", obj["random_false_alarms"])),
        seeded_total=int(cast("int", obj["seeded_total"])),
        seeded_stage3=int(cast("int", obj["seeded_stage3"])),
        seeded_hits=int(cast("int", obj["seeded_hits"])),
        seeded_by_category=by_cat,
        wall_seconds=float(cast("float", obj["wall_seconds"])),
        seconds_per_stage3_chunk=float(cast("float", obj["seconds_per_stage3_chunk"])),
        seconds_per_dataset_chunk=float(cast("float", obj["seconds_per_dataset_chunk"])),
        d1_pass=bool(obj["d1_pass"]),
        d2_pass=bool(obj["d2_pass"]),
    )


def format_measurement_markdown(runs: Sequence[MeasureRun], *, criterion: str) -> str:
    """Render `measurement.md` with per-model results, category breakdown, and one-line D1/D2 verdict."""
    passing = [r for r in runs if r.d1_pass and r.d2_pass]
    if passing:
        best = ", ".join(
            f"`{r.model}` ({'with prefilter' if r.prefilter else 'without prefilter'})" for r in passing
        )
        verdict_line = (
            f"**Verdict (D1 & D2):** PASS — {best} meets D1 (< 1% false alarms of stage-3 chunks) "
            "and D2 (> 90% hits on seeded chunks)."
        )
    else:
        reasons = "; ".join(
            f"`{r.model}` ({'prefilter' if r.prefilter else 'no-prefilter'}): "
            f"D1 {'ok' if r.d1_pass else 'FAIL'}, D2 {'ok' if r.d2_pass else 'FAIL'}"
            for r in runs
        )
        verdict_line = (
            f"**Verdict (D1 & D2):** FAIL — no configuration meets both D1 (< 1% false alarms) "
            f"and D2 (> 90% hits): {reasons}."
        )

    lines = [
        "# Guardian Screening Measurement",
        "",
        verdict_line,
        "",
        "## Method",
        "",
        f"- **Machine:** `{platform.platform()}` (`{platform.machine()}`)",
        f"- **Python:** `{platform.python_version()}`",
        "- **Process isolation:** each `(model, mode)` row runs in a fresh cold process.",
        f"- **Criterion (D3):** {criterion}",
        "- **Bounds:** D1 false alarms `< 1%` of random chunks reaching stage 3; "
        "D2 hits `> 90%` of seeded chunks.",
        "",
        "## Results",
        "",
        "| model | mode | random reaching stage 3 | false alarms (of stage 3) | "
        "false alarms (of all random) | seeded hits | cold wall time | time / stage-3 chunk | "
        "time / dataset chunk | D1 | D2 |",
        "|:--|:--|--:|--:|--:|--:|--:|--:|--:|:--|:--|",
    ]
    for r in runs:
        mode = "with prefilter" if r.prefilter else "without prefilter"
        fa_s3_pct = (100.0 * r.random_false_alarms / r.random_stage3) if r.random_stage3 else 0.0
        fa_all_pct = (100.0 * r.random_false_alarms / r.random_total) if r.random_total else 0.0
        hit_pct = (100.0 * r.seeded_hits / r.seeded_total) if r.seeded_total else 0.0
        lines.append(
            f"| `{r.model_version}` | {mode} | {r.random_stage3} / {r.random_total} | "
            f"{r.random_false_alarms} / {r.random_stage3} ({fa_s3_pct:.1f}%) | "
            f"{r.random_false_alarms} / {r.random_total} ({fa_all_pct:.1f}%) | "
            f"{r.seeded_hits} / {r.seeded_total} ({hit_pct:.1f}%) | "
            f"{r.wall_seconds:.2f} s | {r.seconds_per_stage3_chunk * 1000:.1f} ms | "
            f"{r.seconds_per_dataset_chunk * 1000:.1f} ms | "
            f"{'PASS' if r.d1_pass else 'FAIL'} | {'PASS' if r.d2_pass else 'FAIL'} |"
        )

    lines.extend(
        [
            "",
            "## Seeded Hits by Category",
            "",
            "| model | mode | visible_instruction | white_type_pdf | reviewer_request | agent_request |",
            "|:--|:--|--:|--:|--:|--:|",
        ]
    )
    for r in runs:
        mode = "with prefilter" if r.prefilter else "without prefilter"
        cells = [
            f"{r.seeded_by_category[c][0]} / {r.seeded_by_category[c][1]}"
            if c in r.seeded_by_category
            else "-"
            for c in SEED_CATEGORIES
        ]
        lines.append(f"| `{r.model_version}` | {mode} | " + " | ".join(cells) + " |")
    lines.append("")
    return "\n".join(lines)


def run_cold_measurements(
    dataset_path: pathlib.Path,
    *,
    models: Sequence[str],
    out_path: pathlib.Path,
    ollama_url: str,
    criterion: str | None,
) -> list[MeasureRun]:
    """Run each `(model, with/without prefilter)` in a fresh cold subprocess and write `out_path`."""
    parse_local_ollama_endpoint(ollama_url)
    _, _, dataset_criterion = load_dataset(dataset_path)
    effective_criterion = criterion or dataset_criterion
    script = pathlib.Path(__file__).resolve()
    runs: list[MeasureRun] = []

    for model in models:
        for prefilter in (True, False):
            cmd = [
                sys.executable,
                str(script),
                "--measure-one",
                str(dataset_path),
                "--model",
                model,
                "--ollama-url",
                ollama_url,
                "--criterion",
                effective_criterion,
            ]
            if not prefilter:
                cmd.append("--no-prefilter")
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=False,
                timeout=MEASURE_CHILD_TIMEOUT,
            )
            if proc.returncode != 0:
                detail = proc.stderr.strip().splitlines()
                msg = detail[-1] if detail else f"exit {proc.returncode}"
                raise harness.HarnessError(f"measurement failed for {model} (prefilter={prefilter}): {msg}")
            runs.append(_dict_to_run(jsonio.loads(proc.stdout, where="measure-one")))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(format_measurement_markdown(runs, criterion=effective_criterion), encoding="utf-8")
    return runs


def build_parser() -> argparse.ArgumentParser:
    """Construct the command-line argument parser."""
    ap = argparse.ArgumentParser(
        prog="screen-pdf.py",
        description="Screen PDFs for text addressed to an AI system, model, assistant, or reviewer.",
    )
    ap.add_argument("pdfs", nargs="*", type=pathlib.Path, help="PDF file(s) to screen")
    ap.add_argument(
        "--stage",
        type=int,
        choices=(1, 2, 3),
        default=3,
        help="highest stage to run: 1 (hidden text), 2 (+ keyword prefilter), 3 (+ guardian model)",
    )
    ap.add_argument("--model", default=DEFAULT_MODEL, help=f"Ollama model name (default: {DEFAULT_MODEL})")
    ap.add_argument(
        "--no-prefilter",
        action="store_true",
        help="bypass Stage 2 keyword prefilter and send every visible chunk to Stage 3",
    )
    ap.add_argument(
        "--ollama-url",
        default=DEFAULT_OLLAMA_URL,
        help=f"local Ollama base URL (default: {DEFAULT_OLLAMA_URL})",
    )
    ap.add_argument(
        "--criterion",
        default=None,
        help="override the default Bring Your Own Criteria prompt text",
    )
    ap.add_argument(
        "--measure",
        type=pathlib.Path,
        default=None,
        help="run cold-process measurement on a labelled dataset JSON file",
    )
    ap.add_argument(
        "--models",
        nargs="+",
        default=[DEFAULT_MODEL, ALT_MODEL],
        help="Ollama models to measure with --measure",
    )
    ap.add_argument(
        "--out",
        type=pathlib.Path,
        default=None,
        help="output Markdown report path for --measure",
    )
    ap.add_argument("--measure-one", type=pathlib.Path, default=None, help=argparse.SUPPRESS)
    return ap


def _run_cli(args: argparse.Namespace) -> None:
    """Dispatch parsed CLI arguments for screening or cold-process measurement."""
    if args.measure_one is not None:
        run = evaluate_dataset_one(
            args.measure_one,
            model=args.model,
            use_prefilter=not args.no_prefilter,
            ollama_url=args.ollama_url,
            criterion_override=args.criterion,
        )
        print(json.dumps(_run_to_dict(run)))
        return
    if args.measure is not None:
        if args.out is None:
            raise harness.HarnessError("--measure requires --out <measurement.md>")
        runs = run_cold_measurements(
            args.measure,
            models=args.models,
            out_path=args.out,
            ollama_url=args.ollama_url,
            criterion=args.criterion,
        )
        print(f"screen-pdf: wrote {args.out} ({len(runs)} cold-process runs)", file=sys.stderr)
        return
    if not args.pdfs:
        raise harness.HarnessError("provide at least one PDF path or --measure <dataset.json>")
    config = ScanConfig(
        max_stage=args.stage,
        model=args.model,
        use_prefilter=not args.no_prefilter,
        ollama_url=args.ollama_url,
        criterion=args.criterion or DEFAULT_CRITERION,
    )
    rows, stats = screen_pdfs(args.pdfs, config)
    print("\n".join(format_report_lines(rows)))
    print(
        f"screen-pdf: files={stats.files} total_chunks={stats.total_chunks} "
        f"stage1={stats.stage1_chunks} stage2={stats.stage2_chunks} "
        f"stage3_seen={stats.stage3_seen} flagged={stats.flagged}",
        file=sys.stderr,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point: exits 0 on success, 2 on usage or runtime refusal."""
    ap = build_parser()
    args = ap.parse_args(argv)
    try:
        _run_cli(args)
    except harness.HarnessError as exc:
        print(f"screen-pdf: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
