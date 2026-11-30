"""Excel parsing: every sheet (hidden ones included and flagged), header row detected rather than assumed
to be row 1, merged cells filled, each data row emitted with its cell range and column headings.
"""
from __future__ import annotations

import datetime as dt

import openpyxl
from openpyxl.utils import get_column_letter

from .model import TABLE, TABLE_ROW, TEXT, Chunk, FileReport, md_table, row_text

TABLE_BLOCK_ROWS = 30
HEADER_SCAN_ROWS = 30


def _fmt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (dt.datetime, dt.date)):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _hidden(dims) -> set[int]:
    out = set()
    for key, d in dims.items():
        if d.hidden:
            lo = getattr(d, "min", None) or key
            hi = getattr(d, "max", None) or lo
            if isinstance(lo, str):  # column dims keyed by letter
                lo = hi = openpyxl.utils.column_index_from_string(lo)
            out.update(range(int(lo), int(hi) + 1))
    return out


def _header_row(grid: dict[int, list[str]]) -> int | None:
    """First row (within the first rows) that looks like column headings: several non-numeric cells,
    close to the widest such row. Headers often do not start on row 1."""
    scored = []
    for r in sorted(grid)[:HEADER_SCAN_ROWS]:
        vals = list(dict.fromkeys(v for v in grid[r] if v))   # distinct: a merged title row counts once
        text_cells = sum(1 for v in vals if not _is_num(v))
        scored.append((r, text_cells, len(vals)))
    if not scored:
        return None
    best = max(s[1] for s in scored)
    if best < 2:
        return None
    for r, tc, n in scored:
        if tc >= max(2, 0.6 * best) and tc >= 0.6 * n:
            return r
    return None


def _is_num(v: str) -> bool:
    try:
        float(v.replace(",", "").replace("$", ""))
        return True
    except ValueError:
        return False


def parse_xlsx(path, sol: str, rel: str, rep: FileReport) -> list[Chunk]:
    wb = openpyxl.load_workbook(path, data_only=True)       # cached values
    wbf = openpyxl.load_workbook(path, data_only=False)     # formulas
    chunks: list[Chunk] = []
    sheets_meta = []
    for ws in wb.worksheets:
        wsf = wbf[ws.title]
        name = ws.title
        state = ws.sheet_state
        hcols, hrows = _hidden(ws.column_dimensions), _hidden(ws.row_dimensions)
        maxc = ws.max_column
        # grid of formatted values, merged ranges filled from their top-left cell
        grid: dict[int, list[str]] = {}
        no_cache = []
        for row in ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=maxc):
            vals = []
            for c in row:
                v = _fmt(c.value)
                if not v:
                    f = wsf[c.coordinate].value
                    if isinstance(f, str) and f.startswith("="):
                        no_cache.append(c.coordinate)
                        v = f"[formula {f}]"
                vals.append(v)
            if any(vals):
                grid[row[0].row] = vals
        for mr in ws.merged_cells.ranges:
            top = grid.get(mr.min_row, [""] * maxc)[mr.min_col - 1] if mr.min_row in grid else ""
            for r in range(mr.min_row, mr.max_row + 1):
                if r in grid:
                    for c in range(mr.min_col, mr.max_col + 1):
                        if not grid[r][c - 1]:
                            grid[r][c - 1] = top

        flags = []
        if state != "visible":
            flags.append(f"sheet is {state}")
        if hcols:
            flags.append("hidden columns " + ", ".join(get_column_letter(c) for c in sorted(hcols)))
        if hrows:
            flags.append(f"hidden rows {sorted(hrows)[:20]}")
        base_meta = {"sheet_state": state, "hidden_columns": [get_column_letter(c) for c in sorted(hcols)]}
        sheets_meta.append({"sheet": name, "state": state, "rows": len(grid), "cols": maxc,
                            "hidden_cols": base_meta["hidden_columns"], "hidden_rows": sorted(hrows)})
        if flags:
            rep.add("warn", f"sheet '{name}': {'; '.join(flags)} — included in the parse and marked as hidden.")
        if no_cache:
            rep.add("warn", f"sheet '{name}': {len(no_cache)} formula cells have no saved value "
                            f"(e.g. {', '.join(no_cache[:5])}); formula text kept instead.")
        if not grid:
            rep.add("info", f"sheet '{name}' is empty.")
            continue

        hr = _header_row(grid)
        rows_sorted = sorted(grid)
        last_col = get_column_letter(maxc)
        if hr is None:
            # list or free-form sheet: keep cells with their addresses
            lines = [f"{get_column_letter(ci+1)}{r}: {v}" for r in rows_sorted for ci, v in enumerate(grid[r]) if v]
            for b in range(0, len(lines), 60):
                chunks.append(Chunk(sol, rel, TEXT, "\n".join(lines[b:b + 60]),
                                    {"sheet": name, "cells": f"A{rows_sorted[0]}:{last_col}{rows_sorted[-1]}"},
                                    "openpyxl", base_meta))
            rep.add("info", f"sheet '{name}': no header row found; cells kept with their addresses.")
            continue

        header = [h + (" (hidden column)" if (i + 1) in hcols and h else "") for i, h in enumerate(grid[hr])]
        header = [h or f"Column {get_column_letter(i+1)}" for i, h in enumerate(header)]
        pre = [r for r in rows_sorted if r < hr]
        if pre:
            txt = "\n".join(f"{get_column_letter(ci+1)}{r}: {v}" for r in pre for ci, v in enumerate(grid[r]) if v)
            chunks.append(Chunk(sol, rel, TEXT, txt, {"sheet": name, "cells": f"A{pre[0]}:{last_col}{pre[-1]}"},
                                "openpyxl", base_meta))
        if hr != 1:
            rep.add("info", f"sheet '{name}': column headings found on row {hr}, not row 1.")
        data_rows = [r for r in rows_sorted if r > hr]
        for b in range(0, len(data_rows), TABLE_BLOCK_ROWS):
            blk = data_rows[b:b + TABLE_BLOCK_ROWS]
            chunks.append(Chunk(sol, rel, TABLE, md_table(header, [grid[r] for r in blk]),
                                {"sheet": name, "cells": f"A{hr}:{last_col}{blk[-1]}", "header_row": hr},
                                "openpyxl", base_meta))
        for r in data_rows:
            rt = row_text(header, grid[r])
            if rt:
                meta = dict(base_meta, hidden_row=r in hrows)
                chunks.append(Chunk(sol, rel, TABLE_ROW, rt, {"sheet": name, "cells": f"A{r}:{last_col}{r}", "row": r},
                                    "openpyxl", meta))
        # comments are easy to miss and sometimes carry instructions
        for row in ws.iter_rows():
            for c in row:
                if c.comment and c.comment.text.strip():
                    chunks.append(Chunk(sol, rel, TEXT, f"Comment on {c.coordinate}: {c.comment.text.strip()}",
                                        {"sheet": name, "cells": c.coordinate}, "openpyxl", base_meta))

    rep.metrics.update(sheets=sheets_meta)
    return chunks
