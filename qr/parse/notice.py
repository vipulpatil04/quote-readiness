"""SAM.gov notice record (notice.json) -> one chunk per field, cited by JSON path."""
from __future__ import annotations

import ast
import html
import json
import re

from .model import NOTICE_FIELD, TEXT, Chunk, FileReport, chunk_lines


def _maybe_literal(v):
    """Some exports store lists as Python-literal strings; accept both."""
    if isinstance(v, str) and v.strip()[:2] in ("[{", "{'", "['"):
        try:
            return ast.literal_eval(v), True
        except (ValueError, SyntaxError):
            pass
    return v, False


def _strip_html(s: str) -> str:
    s = re.sub(r"<br\s*/?>|</p>|</li>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    return html.unescape(s)


def parse_notice(path, sol: str, rep: FileReport, attachment_names: list[str]) -> list[Chunk]:
    d = json.loads(path.read_text())
    chunks: list[Chunk] = []
    rel = "notice.json"
    for k, v in d.items():
        if k.startswith("_"):
            continue
        v, was_literal = _maybe_literal(v)
        if was_literal:
            rep.add("info", f"field '{k}' was a Python-literal string; parsed into a list.")
        if k == "description" and isinstance(v, str):
            lines = _strip_html(v).replace(" ", " ").split("\n")
            pieces, _ = chunk_lines(lines, None, overlap_lines=0)
            for i, (t, sec) in enumerate(pieces, 1):
                chunks.append(Chunk(sol, rel, TEXT, f"Notice description (part {i}):\n{t}",
                                    {"json_path": "description", "section": sec, "part": f"part {i}"}, "json"))
        elif isinstance(v, list) and v and isinstance(v[0], dict):
            for i, item in enumerate(v):
                txt = "; ".join(f"{a}={b}" for a, b in item.items() if b not in (None, "") and a != "sha256")
                chunks.append(Chunk(sol, rel, NOTICE_FIELD, f"{k}[{i}]: {txt}", {"json_path": f"{k}[{i}]"}, "json"))
        else:
            val = v if isinstance(v, str) else json.dumps(v)
            chunks.append(Chunk(sol, rel, NOTICE_FIELD, f"{k}: {val}", {"json_path": k}, "json"))

    # does the notice's attachment list match the files we actually have?
    listed = d.get("attachments")
    listed, _ = _maybe_literal(listed)
    if isinstance(listed, list):
        names = {a.get("name") for a in listed if isinstance(a, dict)}
        have = set(attachment_names)
        missing, extra = sorted(names - have), sorted(have - names)
        if missing:
            rep.add("warn", f"notice lists attachments not in the package: {missing}")
        if extra:
            rep.add("warn", f"package has files the notice does not list: {extra}")
        rep.metrics["notice_attachments_listed"] = len(names)
    rep.metrics["fields"] = sum(1 for k in d if not k.startswith("_"))
    return chunks
