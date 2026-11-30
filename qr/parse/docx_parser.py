"""Word parsing: body walked in document order (paragraphs, tables, content controls), headings tracked
as sections, tables kept as rows, legacy form checkboxes rendered as [X]/[ ].

DOCX has no fixed pages, so locations are section + paragraph index or table/row index.
"""
from __future__ import annotations

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from .model import TABLE, TABLE_ROW, TEXT, Chunk, FileReport, cell_str, chunk_lines, md_table, row_text

TABLE_BLOCK_ROWS = 25


def el_text(el) -> str:
    """Text of an XML element in order, including content controls and legacy checkbox state."""
    out = []
    for e in el.iter():
        tag = e.tag
        if tag == qn("w:t"):
            out.append(e.text or "")
        elif tag == qn("w:tab"):
            out.append("\t")
        elif tag in (qn("w:br"), qn("w:cr")):
            out.append("\n")
        elif tag == qn("w:checkBox"):   # legacy form checkbox: state lives in w:checked or w:default
            node = e.find(qn("w:checked"))
            if node is None:
                node = e.find(qn("w:default"))
            v = node.get(qn("w:val"), "1") if node is not None else "0"
            out.append("[X] " if v in ("1", "true") else "[ ] ")
    return "".join(out)


def _blocks(parent):
    for child in parent.iterchildren():
        if child.tag == qn("w:p"):
            yield "p", child
        elif child.tag == qn("w:tbl"):
            yield "tbl", child
        elif child.tag == qn("w:sdt"):
            content = child.find(qn("w:sdtContent"))
            if content is not None:
                yield from _blocks(content)


def _is_heading(p: Paragraph, text: str) -> bool:
    try:
        name = (p.style.name or "").lower()
    except Exception:
        name = ""
    if name.startswith(("heading", "title")):
        return True
    runs = [r for r in p.runs if r.text.strip()]
    return 3 < len(text) < 90 and bool(runs) and all(r.bold for r in runs) and not text.endswith(".")


def parse_docx(path, sol: str, rel: str, rep: FileReport) -> list[Chunk]:
    doc = Document(path)
    body = doc.element.body
    chunks: list[Chunk] = []
    section = None
    para_buf: list[tuple[int, str]] = []
    para_idx = table_idx = 0
    n_checkbox = 0

    def flush():
        nonlocal para_buf, section
        if not para_buf:
            return
        lines = [t for _, t in para_buf]
        first = para_buf[0][0]
        pieces, _ = chunk_lines(lines, section, overlap_lines=0)
        # paragraph range per piece is approximate when a run of paragraphs is split; record the whole span
        for t, sec in pieces:
            chunks.append(Chunk(sol, rel, TEXT, t, {"section": sec, "paragraphs": f"{first}-{para_buf[-1][0]}"},
                                "docx"))
        para_buf = []

    for kind, el in _blocks(body):
        if kind == "p":
            para_idx += 1
            text = el_text(el).strip()
            if not text:
                continue
            n_checkbox += text.count("[X]") + text.count("[ ]")
            p = Paragraph(el, doc._body)
            if _is_heading(p, text):
                flush()
                section = text[:90]
            para_buf.append((para_idx, text))
        else:
            flush()
            table_idx += 1
            _table(Table(el, doc._body), sol, rel, section, table_idx, chunks, rep)

    flush()

    # headers / footers (often carry solicitation number, revision dates)
    seen = set()
    for s in doc.sections:
        for part, hf in (("header", s.header), ("footer", s.footer)):
            try:
                t = "\n".join(el_text(p._p).strip() for p in hf.paragraphs if el_text(p._p).strip())
            except Exception:
                continue
            if t and t not in seen:
                seen.add(t)
                chunks.append(Chunk(sol, rel, TEXT, t, {"part": part}, "docx"))

    rep.metrics.update(paragraphs=para_idx, tables=table_idx, checkboxes=n_checkbox)
    rep.add("info", "Word file: no fixed pages, so citations use section + paragraph/table index.")
    if n_checkbox:
        rep.add("info", f"{n_checkbox} form checkboxes read with their checked state.")
    return chunks


def _table(t: Table, sol, rel, section, tidx, chunks, rep: FileReport) -> None:
    rows = []
    for r in t.rows:
        seen, cells = set(), []
        for c in r.cells:              # merged cells repeat the same _tc; keep one copy
            if id(c._tc) in seen:
                continue
            seen.add(id(c._tc))
            cells.append(cell_str(el_text(c._tc)))
        if any(cells):
            rows.append(cells)
    if not rows:
        return
    caption = None
    if len(rows) > 1 and len(set(x for x in rows[0] if x)) == 1 and len(rows[0]) != len(rows[1]):
        caption = rows[0][0]           # full-width title row
        rows = rows[1:]
    ncols = max(len(r) for r in rows)
    loc = {"section": caption or section, "table": tidx}
    if ncols <= 2:
        # label/value table (forms): keep each value next to its label
        for ri, r in enumerate(rows, 1):
            txt = ": ".join(x for x in r if x)
            if txt:
                chunks.append(Chunk(sol, rel, TABLE_ROW, txt, {**loc, "row": ri}, "docx"))
        chunks.append(Chunk(sol, rel, TABLE, "\n".join(": ".join(x for x in r if x) for r in rows), loc, "docx"))
        return
    header, data = rows[0], rows[1:]
    if len({len(r) for r in rows}) > 1:
        rep.add("warn", f"table {tidx}: rows have different numbers of cells (merged cells); "
                        "some values may sit under the wrong column heading.")
    for b in range(0, max(1, len(data)), TABLE_BLOCK_ROWS):
        block = data[b:b + TABLE_BLOCK_ROWS]
        chunks.append(Chunk(sol, rel, TABLE, md_table(header, block), {**loc, "rows": f"{b+1}-{b+len(block)}"}, "docx"))
    for ri, r in enumerate(data, 1):
        rt = row_text(header, r)
        if rt:
            chunks.append(Chunk(sol, rel, TABLE_ROW, rt, {**loc, "row": ri}, "docx"))
