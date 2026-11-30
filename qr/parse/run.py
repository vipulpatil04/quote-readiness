"""Parse every solicitation folder once and persist: chunks.jsonl + parse report (JSON and Markdown)."""
from __future__ import annotations

import hashlib
import json
import os
import time

# One tesseract thread per worker process: with 4 workers x N OpenMP threads the CPU was oversubscribed
# (1-page PDFs took 30-100 s). Parallelism comes from the process pool instead.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .docx_parser import parse_docx
from .model import FileReport, assign_ids
from .notice import parse_notice
from .pdf import parse_pdf
from .xlsx_parser import parse_xlsx

PARSER_VERSION = "parse-v1"


def _parse_one(job):
    sol_dir, path, verify = job
    sol = sol_dir.name
    rel = path.relative_to(sol_dir).as_posix()
    ext = path.suffix.lower().lstrip(".")
    rep = FileReport(sol, rel, ext)
    t0 = time.time()
    try:
        if ext == "pdf":
            chunks = parse_pdf(path, sol, rel, rep, verify=verify)
        elif ext == "docx":
            chunks = parse_docx(path, sol, rel, rep)
        elif ext in ("xlsx", "xlsm"):
            chunks = parse_xlsx(path, sol, rel, rep)
        elif ext == "json":
            names = [p.name for p in (sol_dir / "attachments").iterdir()]
            chunks = parse_notice(path, sol, rep, names)
        else:
            chunks = []
            rep.add("error", f"unsupported file type .{ext}")
    except Exception as e:
        chunks = []
        rep.add("error", f"parser crashed: {type(e).__name__}: {e}")
        rep.metrics["traceback"] = traceback.format_exc()[-2000:]
    rep.seconds = round(time.time() - t0, 2)
    assign_ids(chunks)
    rep.chunks = len(chunks)
    rep.status = _status(rep)
    return [c.to_dict() for c in chunks], rep.__dict__


def _status(rep: FileReport) -> str:
    sev = [i["severity"] for i in rep.issues]
    if rep.chunks == 0 or "error" in sev:
        return "failed"
    m = rep.metrics
    if m.get("pages"):
        unreadable = len(m.get("empty_pages", []))
        weak_ocr = m.get("ocr_pages", 0) if (m.get("ocr_mean_conf") or 100) < 75 else 0
        if (unreadable + weak_ocr) / m["pages"] > 0.25:
            return "poor"
    return "partial" if "warn" in sev else "good"


def _checksums(data_dir: Path) -> list[str]:
    f = data_dir / "SHA256SUMS.json"
    if not f.exists():
        return ["SHA256SUMS.json not found"]
    bad = []
    for rel, want in json.loads(f.read_text()).items():
        p = data_dir / rel
        if not p.exists():
            bad.append(f"missing: {rel}")
        elif hashlib.sha256(p.read_bytes()).hexdigest() != want:
            bad.append(f"checksum mismatch: {rel}")
    return bad


def parse_all(data_dir: Path, out_dir: Path, only: list[str] | None = None, verify: bool = True,
              workers: int = 4) -> dict:
    t0 = time.time()
    jobs = []
    for sol_dir in sorted(p for p in data_dir.iterdir() if p.is_dir()):
        if only and sol_dir.name not in only:
            continue
        files = sorted((sol_dir / "attachments").iterdir()) if (sol_dir / "attachments").exists() else []
        if (sol_dir / "notice.json").exists():
            files = [sol_dir / "notice.json"] + files
        jobs += [(sol_dir, f, verify) for f in files if f.is_file()]

    with ProcessPoolExecutor(max_workers=workers) as ex:
        results = list(ex.map(_parse_one, jobs))

    out_dir.mkdir(parents=True, exist_ok=True)
    chunks = [c for cs, _ in results for c in cs]
    reports = [r for _, r in results]
    with open(out_dir / "chunks.jsonl", "w") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    summary = {
        "parser_version": PARSER_VERSION,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "seconds": round(time.time() - t0, 1),
        "files": len(reports),
        "chunks": len(chunks),
        "status_counts": {s: sum(r["status"] == s for r in reports) for s in ("good", "partial", "poor", "failed")},
        "data_integrity": _checksums(data_dir) or "all files match SHA256SUMS.json",
        "verify_spot_check": verify,
    }
    (out_dir / "parse_report.json").write_text(json.dumps({"summary": summary, "files": reports}, indent=1))
    (out_dir / "parse_report.md").write_text(_markdown(summary, reports))
    return summary


def _markdown(summary: dict, reports: list[dict]) -> str:
    L = ["# Parse report", "",
         f"Parser `{summary['parser_version']}`, generated {summary['generated']}, "
         f"{summary['files']} files -> {summary['chunks']} chunks in {summary['seconds']} s.", "",
         f"Status: {summary['status_counts']}. Data integrity: {summary['data_integrity']}.", "",
         "**How status is decided:** `failed` = crash or no content; `poor` = over 25% of pages unreadable or read "
         "by low-confidence OCR; `partial` = parsed, but with warnings below (scans, hidden content, disagreements); "
         "`good` = no warnings.", "",
         "| Solicitation | File | Type | Status | Pages/Sheets | OCR pages | Tables | Chunks | Sec |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in reports:
        m = r["metrics"]
        size = m.get("pages") or (len(m["sheets"]) if "sheets" in m else (m.get("paragraphs") and f"{m['paragraphs']} paras") or "")
        L.append(f"| {r['solicitation']} | {r['file']} | {r['file_type']} | **{r['status']}** | {size} | "
                 f"{m.get('ocr_pages', '')} | {m.get('tables', '')} | {r['chunks']} | {r['seconds']} |")
    L += ["", "## Per-file findings", ""]
    for r in reports:
        if not r["issues"]:
            continue
        L.append(f"### {r['solicitation']} / {r['file']} — {r['status']}")
        for i in r["issues"]:
            L.append(f"- **{i['severity']}**: {i['msg']}")
        sc = r["metrics"].get("spot_check")
        if sc:
            L.append("- spot check (text layer vs OCR word overlap): " +
                     ", ".join(f"p.{s['page']} {s['overlap']:.0%}" for s in sc))
        L.append("")
    L += ["## Known blind spots", "",
          "- Tables on scanned pages are kept as OCR text, not rows/columns.",
          "- Reading order on multi-column PDF pages relies on position sorting; it is not verified per page.",
          "- Flattened (non-fillable) forms: a value printed apart from its label is kept as text but not paired.",
          "- Word files have no page numbers; citations use section + paragraph/table index.",
          "- Multi-row spreadsheet headings are reduced to one heading row.", ""]
    return "\n".join(L)
