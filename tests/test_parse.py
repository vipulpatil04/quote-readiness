"""Parse regression checks against facts verified by hand in the source files.

Run after `python -m qr parse`:  pytest -q tests/test_parse.py
Each case names the hard thing it guards (scan, gibberish font, header not on row 1, hidden columns, ...).
"""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHUNKS = ROOT / "parsed" / "chunks.jsonl"
REPORT = ROOT / "parsed" / "parse_report.json"


@pytest.fixture(scope="module")
def chunks():
    if not CHUNKS.exists():
        pytest.skip("run `python -m qr parse` first")
    return [json.loads(l) for l in CHUNKS.open()]


@pytest.fixture(scope="module")
def report():
    return json.loads(REPORT.read_text())


def find(chunks, sol, file_part, kind=None, contains=None):
    return [c for c in chunks if c["solicitation"] == sol and file_part in c["file"]
            and (kind is None or c["kind"] == kind) and (contains is None or contains.lower() in c["text"].lower())]


def test_every_chunk_has_origin(chunks):
    for c in chunks:
        assert c["solicitation"] and c["file"] and c["location"] and c["method"], c["id"]


def test_ids_unique(chunks):
    assert len({c["id"] for c in chunks}) == len(chunks)


def test_no_file_failed(report):
    assert report["summary"]["status_counts"]["failed"] == 0
    assert report["summary"]["data_integrity"] == "all files match SHA256SUMS.json"


def test_gibberish_font_replaced_by_ocr(chunks):
    # Brand Name Justification p.2 text layer is a +3 shifted font ("'XH WR WKH" = "Due to the")
    hits = find(chunks, "36C25626Q1283", "Brand Name Justification", contains="brand name only")
    assert hits and all(h["method"] == "ocr" for h in hits)
    assert hits[0]["location"]["page"] == 2


def test_scanned_pdf_ocr(chunks):
    # 2015-4265.pdf has no text layer on any of its 11 pages
    hits = find(chunks, "36C24526Q0502", "2015-4265.pdf", contains="wage determination")
    assert hits and hits[0]["method"] == "ocr"


def test_price_sheet_header_not_row_1(chunks):
    # headings are on row 5 under a merged title row; CLIN must stay attached to its title
    rows = find(chunks, "2031JW26Q00082", "Price Sheet", kind="table_row", contains="PAN-U42-EOD-2HR-L25")
    assert rows and "CLIN: 1" in rows[0]["text"] and rows[0]["location"]["cells"] == "A6:J6"


def test_bom_quantity_attached_to_line_item(chunks):
    rows = find(chunks, "7571TE26Q00072", "BOM.xlsx", kind="table_row", contains="C8375-E-G2")
    assert rows and "Qty: 4" in rows[0]["text"]


def test_hidden_columns_and_sheet_flagged(chunks, report):
    rows = find(chunks, "36C26226Q1184", "Cost Worksheet", kind="table_row", contains="General Radiology")
    assert rows and "Qty: 30931" in rows[0]["text"] and "(hidden column)" in rows[0]["text"]
    rep = next(r for r in report["files"] if "Cost Worksheet" in r["file"])
    msgs = " ".join(i["msg"] for i in rep["issues"])
    assert "sheet 'List': sheet is hidden" in msgs


def test_form_field_value_with_label(chunks):
    f = find(chunks, "140A2326Q0259", "IEE_Representation_Form", kind="form_field", contains="Notice Number")
    assert f and "Solicitation 140A2326Q0259" in f[0]["text"]


def test_notice_fields(chunks):
    f = find(chunks, "FA460026Q0077", "notice.json", kind="notice_field", contains="response_deadline:")
    assert any("2026-08-18T11:00:00-05:00" in c["text"] for c in f)
