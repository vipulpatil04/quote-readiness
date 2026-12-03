"""Render a quote-readiness package as a PDF a rep can read in ten minutes. Every fact shows its source."""
from __future__ import annotations

import json

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ST = getSampleStyleSheet()
SMALL = ParagraphStyle("small", parent=ST["BodyText"], fontSize=7.5, leading=9.5, textColor=colors.HexColor("#444444"))
BODY = ParagraphStyle("body", parent=ST["BodyText"], fontSize=9, leading=11.5)
H1, H2 = ST["Title"], ST["Heading2"]

KEY_FIELDS = ["solicitation_number", "title", "agency", "response_deadline", "questions_deadline", "set_aside",
              "naics_code", "brand_requirement", "submission_method", "place_of_delivery",
              "delivery_or_period_of_performance", "evaluation_basis"]


def _esc(s) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _val(v) -> str:
    if v is None:
        return "<i>not stated in the package</i>"
    if isinstance(v, (dict, list)):
        if isinstance(v, list) and v and all(isinstance(x, str) for x in v):
            return "<br/>".join("• " + _esc(x) for x in v)
        return _esc(json.dumps(v, ensure_ascii=False))[:900]
    return _esc(v)


def _srcs(sources) -> str:
    if not sources:
        return "<i>no verified source</i>"
    return "<br/>".join(f"{_esc(s.get('file'))} — {_esc(s.get('location'))}: “{_esc(str(s.get('quote'))[:140])}”"
                        for s in sources[:3])


def render_pdf(result: dict, path) -> None:
    doc = SimpleDocTemplate(str(path), pagesize=letter, leftMargin=0.6 * inch, rightMargin=0.6 * inch,
                            topMargin=0.6 * inch, bottomMargin=0.6 * inch,
                            title=f"Quote readiness {result['solicitation']}")
    it = result["intake"]
    story = [Paragraph(f"Quote readiness: {_esc(result['solicitation'])}", H1),
             Paragraph(f"Run {result['run_id']} · status <b>{result['status']}</b> · model {_esc(result['model'])} · "
                       f"{result['stats']['fields_recorded']}/{result['stats']['fields_total']} fields recorded · "
                       f"{len(result['conflicts'])} conflicts · {len(result['gaps'])} gaps", SMALL), Spacer(1, 6)]
    if result["status"] != "finished":
        story.append(Paragraph(f"<b>Incomplete run:</b> {_esc(result['reason'])}. Fields marked missing were not reached.", BODY))

    s = it.get("suitable_for_it_reseller", {})
    story += [Paragraph("Verdict", H2), Paragraph(f"<b>Suitable for an IT reseller:</b> {_val(s.get('value'))}", BODY),
              Paragraph(_srcs(s.get("sources")), SMALL), Spacer(1, 4)]

    def table(fields):
        rows = [[Paragraph("<b>Field</b>", SMALL), Paragraph("<b>Value</b>", SMALL), Paragraph("<b>Source</b>", SMALL)]]
        for f in fields:
            v = it.get(f) or {}
            val = _val(v.get("value"))
            if v.get("note"):
                val += f"<br/><font size=7 color='#666666'>note: {_esc(v['note'])}</font>"
            if v.get("replaced"):
                r = v["replaced"]
                val += (f"<br/><font size=7 color='#9a3412'>replaced: {_val(r.get('old_value'))} "
                        f"({_srcs(r.get('sources'))})</font>")
            rows.append([Paragraph(f.replace("_", " "), SMALL), Paragraph(val, BODY), Paragraph(_srcs(v.get("sources")), SMALL)])
        t = Table(rows, colWidths=[1.35 * inch, 2.9 * inch, 3.05 * inch], repeatRows=1)
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cccccc")),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee"))]))
        return t

    story += [Paragraph("Key facts", H2), table(KEY_FIELDS)]

    li = (it.get("line_items") or {}).get("value")
    story.append(Paragraph("Line items", H2))
    if isinstance(li, list) and li:
        rows = [[Paragraph(f"<b>{h}</b>", SMALL) for h in ("#", "Description", "Mfr / part", "Qty", "Unit")]]
        for x in li[:60]:
            x = x if isinstance(x, dict) else {"description": x}
            rows.append([Paragraph(_esc(x.get("line_number", "")), SMALL), Paragraph(_esc(x.get("description", ""))[:200], SMALL),
                         Paragraph(_esc(f"{x.get('manufacturer') or ''} {x.get('part_number') or ''}"), SMALL),
                         Paragraph(_esc(x.get("quantity", "")), SMALL), Paragraph(_esc(x.get("unit", "")), SMALL)])
        t = Table(rows, colWidths=[0.5 * inch, 3.6 * inch, 1.8 * inch, 0.6 * inch, 0.8 * inch], repeatRows=1)
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cccccc"))]))
        story += [t, Paragraph("Source: " + _srcs((it.get("line_items") or {}).get("sources")), SMALL)]
    else:
        story.append(Paragraph(_val(li), BODY))

    def issues(title, items):
        out = [Paragraph(title, H2)]
        if not items:
            return out + [Paragraph("None found.", BODY)]
        for i, x in enumerate(items, 1):
            block = [Paragraph(f"<b>{i}. {_esc(x['description'])}</b>" + (f" <font size=7>(field: {_esc(x['field'])})</font>" if x.get("field") else ""), BODY),
                     Paragraph(_srcs(x.get("sides")), SMALL)]
            if x.get("question"):
                block.append(Paragraph(f"<i>Draft question:</i> {_esc(x['question'])}", BODY))
            out.append(KeepTogether(block + [Spacer(1, 4)]))
        return out

    story += issues("Conflicts", result["conflicts"]) + issues("Gaps", result["gaps"])
    rest = [f for f in it if f not in KEY_FIELDS + ["line_items", "suitable_for_it_reseller"]]
    story += [Paragraph("All other intake fields", H2), table(rest)]
    story.append(Paragraph(f"Generated from trace runs/{result['run_id']}/trace.jsonl. Quotes are checked against the parsed "
                           "source text; 'no verified source' means the agent's citation could not be confirmed.", SMALL))
    doc.build(story)
