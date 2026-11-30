"""PDF parsing: text layer first, OCR for pages without one, tables kept as rows, AcroForm fields.

Quality signals recorded per page (how we know it went well or badly):
- chars on the text layer; pages under MIN_TEXT_CHARS are OCR'd
- Tesseract mean word confidence and share of low-confidence words on OCR'd pages
- garble score on text-layer pages (share of tokens that are common English words)
- spot check: OCR a sample text-layer page and compare word overlap with the text layer
"""
from __future__ import annotations

import io
import re
import statistics

import pymupdf
import pytesseract
from PIL import Image

from .model import (FORM_FIELD, TABLE, TABLE_ROW, TEXT, Chunk, FileReport, cell_str, chunk_lines, clean,
                    md_table, row_text)

MIN_TEXT_CHARS = 50
GARBLE_SUSPECT = 0.06  # below this common-word ratio a text-layer page is re-read by OCR
OCR_DPI = 300
LOW_CONF = 60          # tesseract word confidence considered unreliable
TABLE_BLOCK_ROWS = 25  # rows per table chunk (header repeated in each)
COMMON = set("the and of to a in for is be shall or with by on as this that are any will from all not at an "
             "contractor government offeror quote".split())


def ocr_page(page) -> tuple[str, float | None, int, float]:
    """Return (text in reading order, mean confidence, word count, share of low-confidence words)."""
    pix = page.get_pixmap(dpi=OCR_DPI)
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    d = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
    lines: dict = {}
    confs = []
    for i, w in enumerate(d["text"]):
        if not w.strip():
            continue
        c = float(d["conf"][i])
        if c >= 0:
            confs.append(c)
        lines.setdefault((d["block_num"][i], d["par_num"][i], d["line_num"][i]), []).append(w)
    out, prev_par = [], None
    for (b, p, _), words in lines.items():          # dict order == tesseract reading order
        if prev_par is not None and (b, p) != prev_par:
            out.append("")
        out.append(" ".join(words))
        prev_par = (b, p)
    mean = round(statistics.mean(confs), 1) if confs else None
    low = round(sum(c < LOW_CONF for c in confs) / len(confs), 3) if confs else 0.0
    return "\n".join(out), mean, len(confs), low


def garble_score(text: str) -> float | None:
    """Share of alphabetic tokens that are common English words. Normal prose ~0.2-0.4; garbled < 0.05."""
    words = re.findall(r"[A-Za-z]+", text.lower())
    if len(words) < 40:
        return None
    return round(sum(w in COMMON for w in words) / len(words), 3)


def no_vowel_share(text: str) -> float | None:
    """Share of 3+ letter tokens with no vowel. English prose ~0.02-0.08; shifted-font gibberish ('WKH DQG') > 0.25."""
    words = [w for w in re.findall(r"[A-Za-z]{3,}", text.lower())]
    if len(words) < 30:
        return None
    return round(sum(not re.search(r"[aeiouy]", w) for w in words) / len(words), 3)


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]{3,}", text.lower())}


def parse_pdf(path, sol: str, rel: str, rep: FileReport, verify: bool = True) -> list[Chunk]:
    doc = pymupdf.open(path)
    chunks: list[Chunk] = []
    pages_info = []
    section = None
    prev_tab = None       # last table seen: for joining tables that run across pages
    table_no = 0

    for i, page in enumerate(doc):
        pno = i + 1
        text = page.get_text("text", sort=True)
        method, conf, low = "text_layer", None, None
        if len(text.strip()) < MIN_TEXT_CHARS:
            has_images = bool(page.get_images())
            otext, conf, nwords, low = ocr_page(page)
            if nwords and len(otext.strip()) > len(text.strip()):
                text, method = otext, "ocr"
            elif not text.strip():
                method = "blank" if not has_images else "image_no_text"
        elif ((g := garble_score(text)) is not None and g < GARBLE_SUSPECT) or (no_vowel_share(text) or 0) > 0.2:
            # text layer exists but reads as gibberish (e.g. fonts with a shifted/custom encoding): try OCR,
            # keep OCR only if it reads clearly better (table/code-heavy pages usually keep their text layer)
            g = g or 0.0
            nv = no_vowel_share(text)
            otext, oconf, nwords, olow = ocr_page(page)
            og, onv = garble_score(otext), no_vowel_share(otext)
            if og is not None and og > max(1.5 * g, 0.08) and (onv or 0) < (nv or 1):
                rep.add("warn", f"p.{pno}: text layer is gibberish (common-word ratio {g}, no-vowel words {nv}); "
                                f"replaced by OCR (ratio {og}, confidence {oconf}).")
                text, method, conf, low = otext, "ocr", oconf, olow
        info = {"page": pno, "method": method, "chars": len(text.strip())}
        if method == "ocr":
            info.update(ocr_conf=conf, ocr_low_conf_share=low)
        else:
            info["garble"] = garble_score(text)
        pages_info.append(info)

        # ---- text chunks (with section tracking) ----
        lines = [ln.rstrip() for ln in clean(text).split("\n")]
        pieces, section = chunk_lines(lines, section)
        for t, sec in pieces:
            chunks.append(Chunk(sol, rel, TEXT, t, {"page": pno, "section": sec}, method,
                                {"ocr_conf": conf} if method == "ocr" else {}))

        # ---- tables (text-layer pages only; OCR'd tables are kept as text, see report) ----
        if method == "text_layer":
            try:
                tabs = page.find_tables().tables
            except Exception as e:  # pymupdf table finder can fail on odd layouts
                rep.add("warn", f"p.{pno}: table detection failed ({type(e).__name__})")
                tabs = []
            for t in tabs:
                rows = [[cell_str(c) for c in r] for r in t.extract()]
                filled = sum(bool(c) for r in rows for c in r)
                if t.col_count < 2 or len(rows) < 2 or filled / max(1, len(rows) * t.col_count) < 0.3:
                    continue  # layout boxes, not real tables
                header = [cell_str(h) for h in t.header.names]
                data = rows if t.header.external else rows[1:]
                h = page.rect.height
                top, bottom = t.bbox[1] / h, t.bbox[3] / h
                continued = (prev_tab is not None and prev_tab["page"] == pno - 1 and prev_tab["bottom"] > 0.7
                             and top < 0.3 and t.col_count == prev_tab["ncols"])
                if continued:
                    tid = prev_tab["tid"]
                    if header != prev_tab["header"]:      # no repeated header: first row is data
                        data = rows
                        header = prev_tab["header"]
                else:
                    table_no += 1
                    tid = table_no
                loc_base = {"page": pno, "section": section, "table": tid}
                if continued:
                    loc_base["continued_from_page"] = prev_tab["first_page"]
                for b in range(0, len(data), TABLE_BLOCK_ROWS):
                    block = data[b:b + TABLE_BLOCK_ROWS]
                    chunks.append(Chunk(sol, rel, TABLE, md_table(header, block),
                                        {**loc_base, "rows": f"{b+1}-{b+len(block)}"}, "text_layer"))
                for ri, r in enumerate(data, 1):
                    rt = row_text(header, r)
                    if rt:
                        chunks.append(Chunk(sol, rel, TABLE_ROW, rt, {**loc_base, "row": ri}, "text_layer"))
                prev_tab = {"page": pno, "bottom": bottom, "ncols": t.col_count, "header": header, "tid": tid,
                            "first_page": prev_tab["first_page"] if continued else pno}

        # ---- fillable form fields: value kept next to its label ----
        for w in page.widgets() or []:
            name, val = cell_str(w.field_name), cell_str(w.field_value)
            if name:
                chunks.append(Chunk(sol, rel, FORM_FIELD, f"{name}: {val or '(blank)'}",
                                    {"page": pno, "section": section}, "acroform",
                                    {"field": name, "filled": bool(val)}))

    # ---- report ----
    n = len(pages_info)
    ocr_pages = [p for p in pages_info if p["method"] == "ocr"]
    empty = [p["page"] for p in pages_info if p["method"] in ("blank", "image_no_text")]
    rep.metrics.update(pages=n, text_layer_pages=n - len(ocr_pages) - len(empty), ocr_pages=len(ocr_pages),
                       empty_pages=empty, tables=table_no, per_page=pages_info,
                       form_fields=sum(c.kind == FORM_FIELD for c in chunks))
    if ocr_pages:
        rng = _ranges([p["page"] for p in ocr_pages])
        confs = [p["ocr_conf"] for p in ocr_pages if p["ocr_conf"] is not None]
        mc = round(statistics.mean(confs), 1) if confs else None
        rep.metrics["ocr_mean_conf"] = mc
        rep.add("warn", f"pages {rng} have no text layer (scanned); read by OCR, mean confidence {mc}. "
                        f"Tables on these pages are kept as plain text, not rows/columns.")
        bad = [p["page"] for p in ocr_pages if (p["ocr_conf"] or 0) < 75 or p["ocr_low_conf_share"] > 0.25]
        if bad:
            rep.add("warn", f"OCR quality is low on pages {_ranges(bad)} (confidence < 75 or > 25% unsure words); "
                            "values there may be misread.")
    if empty:
        rep.add("warn", f"pages {_ranges(empty)} produced no text even after OCR "
                        f"({'image only, e.g. signature/stamp' if any(p['method']=='image_no_text' for p in pages_info) else 'blank'}).")
    garbled = [p["page"] for p in pages_info if p.get("garble") is not None and p["garble"] < 0.03]
    if garbled:
        rep.add("warn", f"pages {_ranges(garbled)}: text layer looks garbled (almost no common English words).")
    if any(c.location.get("continued_from_page") for c in chunks):
        spans = sorted({(c.location['continued_from_page'], c.location['page']) for c in chunks
                        if c.location.get("continued_from_page")})
        rep.add("info", f"joined tables that continue across pages: {_join_spans(spans)}")
    ff = [c for c in chunks if c.kind == FORM_FIELD]
    if ff:
        rep.add("info", f"{len(ff)} fillable form fields read ({sum(c.meta['filled'] for c in ff)} filled).")

    if verify:
        _spot_check(doc, pages_info, rep)
    return chunks


def _spot_check(doc, pages_info, rep: FileReport) -> None:
    """OCR up to two text-layer pages and compare with extracted text: catches hidden/garbled text layers."""
    cands = [p["page"] for p in pages_info if p["method"] == "text_layer" and p["chars"] > 300]
    sample = sorted({cands[0], cands[len(cands) // 2]}) if cands else []
    results = []
    for pno in sample:
        page = doc[pno - 1]
        layer = _words(page.get_text())
        otext, conf, _, _ = ocr_page(page)
        ocr = _words(otext)
        if not ocr:
            continue
        overlap = round(len(layer & ocr) / len(ocr), 2)
        results.append({"page": pno, "overlap": overlap, "ocr_conf": conf})
        if overlap < 0.6:
            rep.add("warn", f"p.{pno}: text layer and OCR disagree (only {overlap:.0%} of OCR words found in text layer); "
                            "text layer may be garbled, incomplete, or a mismatched hidden layer.")
    rep.metrics["spot_check"] = results


def _ranges(nums: list[int]) -> str:
    nums = sorted(set(nums))
    out, start = [], None
    for i, n in enumerate(nums):
        if start is None:
            start = n
        if i == len(nums) - 1 or nums[i + 1] != n + 1:
            out.append(f"{start}" if start == n else f"{start}-{n}")
            start = None
    return ", ".join(out)


def _join_spans(spans) -> str:
    return ", ".join(f"p.{a}->p.{b}" for a, b in spans[:15]) + (" ..." if len(spans) > 15 else "")
