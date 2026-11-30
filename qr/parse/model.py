"""Shared data model for parsed content.

Every chunk carries its origin (solicitation, file, location) and how it was
extracted (method), so any downstream answer can cite file + page/sheet/cell/section.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field

# Chunk kinds
TEXT, TABLE, TABLE_ROW, FORM_FIELD, NOTICE_FIELD = "text", "table", "table_row", "form_field", "notice_field"


@dataclass
class Chunk:
    solicitation: str
    file: str          # relative to the solicitation folder, e.g. "attachments/BOM.xlsx" or "notice.json"
    kind: str          # text | table | table_row | form_field | notice_field
    text: str
    location: dict     # any of: page, pages, sheet, cells, row, section, table, paragraphs, json_path, part
    method: str        # text_layer | ocr | acroform | docx | openpyxl | json
    meta: dict = field(default_factory=dict)
    id: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["location_str"] = loc_str(self.location)
        return d


def assign_ids(chunks: list[Chunk]) -> None:
    """Stable ids: same file + location + position -> same id across re-parses (evals rely on this)."""
    for i, c in enumerate(chunks):
        key = f"{c.solicitation}|{c.file}|{c.kind}|{json.dumps(c.location, sort_keys=True)}|{i}"
        c.id = hashlib.sha1(key.encode()).hexdigest()[:16]


def loc_str(loc: dict) -> str:
    """Human-readable location used in citations."""
    parts = []
    if "page" in loc:
        parts.append(f"p. {loc['page']}")
    if "pages" in loc:
        parts.append(f"pp. {loc['pages']}")
    if "sheet" in loc:
        parts.append(f"sheet '{loc['sheet']}'")
    if "cells" in loc:
        parts.append(f"cells {loc['cells']}")
    if "part" in loc:
        parts.append(loc["part"])
    if "section" in loc and loc["section"]:
        parts.append(f"section '{loc['section']}'")
    if "table" in loc:
        parts.append(f"table {loc['table']}")
    if "row" in loc:
        parts.append(f"row {loc['row']}")
    if "paragraphs" in loc:
        parts.append(f"paragraphs {loc['paragraphs']}")
    if "json_path" in loc:
        parts.append(f"field {loc['json_path']}")
    return ", ".join(parts)


@dataclass
class FileReport:
    solicitation: str
    file: str
    file_type: str
    status: str = "good"            # good | partial | poor | failed
    chunks: int = 0
    seconds: float = 0.0
    metrics: dict = field(default_factory=dict)
    issues: list = field(default_factory=list)   # [{"severity": info|warn|error, "msg": str}]

    def add(self, severity: str, msg: str) -> None:
        self.issues.append({"severity": severity, "msg": msg})


# ---------- text helpers ----------

_WS = re.compile(r"[ \t ]+")


def clean(s) -> str:
    if s is None:
        return ""
    s = str(s).replace("\r", "\n")
    s = _WS.sub(" ", s)
    s = re.sub(r"\n\s*\n+", "\n\n", s)
    return s.strip()


def cell_str(s) -> str:
    """Single-line cell text."""
    return re.sub(r"\s+", " ", clean(s))


_HEADING = re.compile(
    r"^(?:"
    r"(?:SECTION|PART|ARTICLE|ATTACHMENT)\s+[A-Z0-9IVX.-]+\b.{0,70}"   # SECTION B ..., PART II
    r"|52\.2\d\d-\d+\b.{0,90}"                                        # FAR clause numbers
    r"|\d{1,2}(?:\.\d{1,2}){0,3}\.?\s+[A-Z][A-Za-z0-9 ,/&()'-]{2,70}"  # 3.1 Delivery
    r"|[A-Z][A-Z0-9 ,/&()'-]{4,70}"                                   # ALL CAPS LINE
    r")$"
)


def is_heading(line: str) -> bool:
    line = line.strip()
    if len(line) < 4 or len(line) > 90 or line.endswith((".", ",", ";")) and not re.match(r"^\d", line):
        return False
    return bool(_HEADING.match(line))


def chunk_lines(lines: list[str], section: str | None, max_chars: int = 1500, overlap_lines: int = 2):
    """Group lines into ~max_chars chunks. Returns ([(text, section_at_chunk_start)], last_section).

    Section = most recent heading-like line seen, so a chunk can be cited by section as well as page.
    """
    out, buf, buf_sec, size = [], [], section, 0
    for line in lines:
        if is_heading(line):
            if buf and size > 200:          # start a new chunk at a heading if the current one has substance
                out.append(("\n".join(buf).strip(), buf_sec))
                buf, size = [], 0
            section = line.strip()[:90]
            if not buf:
                buf_sec = section
        buf.append(line)
        size += len(line) + 1
        if size >= max_chars:
            out.append(("\n".join(buf).strip(), buf_sec))
            buf = buf[-overlap_lines:] if overlap_lines else []
            size = sum(len(x) + 1 for x in buf)
            buf_sec = section
    if buf and "\n".join(buf).strip():
        out.append(("\n".join(buf).strip(), buf_sec))
    return [(t, s) for t, s in out if t], section


def md_table(header: list[str], rows: list[list[str]]) -> str:
    def esc(x):
        return cell_str(x).replace("|", "/")
    h = [esc(x) or f"col{i+1}" for i, x in enumerate(header)]
    lines = ["| " + " | ".join(h) + " |", "|" + "---|" * len(h)]
    for r in rows:
        r = list(r) + [""] * (len(h) - len(r))
        lines.append("| " + " | ".join(esc(x) for x in r[: len(h)]) + " |")
    return "\n".join(lines)


def row_text(header: list[str], row: list[str]) -> str:
    """'Header: value | Header: value' so a value stays attached to its column heading."""
    parts = []
    for i, v in enumerate(row):
        v = cell_str(v)
        if not v:
            continue
        h = cell_str(header[i]) if i < len(header) else ""
        parts.append(f"{h}: {v}" if h and h != v else v)
    return " | ".join(parts)
