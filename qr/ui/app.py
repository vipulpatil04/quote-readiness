"""Local chat interface. It imports and calls the same functions as the CLI and evals:
qr.agent.qa.ask, qr.agent.task.run_task, qr.trace traces, qr.retrieve index. No second retrieval or agent path.

Start: python -m qr ui   (http://localhost:8501)
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pymupdf  # noqa: E402
import streamlit as st  # noqa: E402

from qr.config import DATA_DIR, PARSED_DIR, RUNS_DIR, LLMConfig  # noqa: E402

st.set_page_config(page_title="Quote readiness", layout="wide")
FEEDBACK = ROOT / "evals" / "feedback" / "corrections.jsonl"
SOLS = sorted(p.name for p in DATA_DIR.iterdir() if p.is_dir())


# ---------------- helpers ----------------
@st.cache_resource
def index():
    from qr.agent.tools import get_index
    return get_index()


def load_trace(run_id: str) -> list[dict]:
    p = RUNS_DIR / run_id / "trace.jsonl"
    return [json.loads(l) for l in p.open()] if p.exists() else []


def load_meta(run_id: str) -> dict:
    p = RUNS_DIR / run_id / "meta.json"
    return json.loads(p.read_text()) if p.exists() else {}


def full_step(rec: dict):
    if rec.get("full_result"):
        p = ROOT / rec["full_result"]
        if p.exists():
            return json.loads(p.read_text())
    return None


@st.cache_data(show_spinner=False)
def pdf_page_png(path: str, page: int) -> bytes:
    d = pymupdf.open(path)
    return d[page - 1].get_pixmap(dpi=110).tobytes("png")


def show_source(c: dict, key: str):
    """Citation view: file, location, quote, parsed content next to the original (PDF page image)."""
    sol, file = c.get("solicitation"), c.get("file")
    ch = index().get(c.get("chunk_id")) if c.get("chunk_id") else None
    st.markdown(f"**{sol} / {file}** — {c.get('location')}  \nquote: “{c.get('quote')}” · match: `{c.get('match', '?')}`"
                + (f" · parsed by `{ch['method']}`" if ch else ""))
    left, right = st.columns(2)
    with left:
        st.caption("Parsed content (what the model saw)")
        st.code((ch or {}).get("text", c.get("text", ""))[:3000], language=None)
    with right:
        loc = (ch or {}).get("location", {})
        path = DATA_DIR / sol / file if sol and file else None
        if path and path.suffix.lower() == ".pdf" and loc.get("page"):
            st.caption(f"Original PDF, page {loc['page']}")
            st.image(pdf_page_png(str(path), int(loc["page"])))
        elif loc.get("sheet"):
            st.caption(f"Spreadsheet: sheet '{loc['sheet']}', cells {loc.get('cells')}")
        elif file == "notice.json":
            st.caption(f"notice.json field {loc.get('json_path')}")
        else:
            st.caption("Word document: no fixed pages; location is section + paragraph/table index.")


def show_steps(run_id: str):
    """Walk through every step of a run in order."""
    tr = load_trace(run_id)
    meta = load_meta(run_id)
    if not tr:
        st.info("no trace")
        return
    st.caption(f"run {run_id} · {meta.get('run_type')} · status **{meta.get('status')}** · {meta.get('steps')} steps · "
               f"{meta.get('seconds')} s · tokens {meta.get('tokens_in')}/{meta.get('tokens_out')} · tool errors "
               f"{meta.get('tool_errors')} · repeated calls {meta.get('repeated_calls')} · prompt {meta.get('prompt_version')} · "
               f"trace: runs/{run_id}/trace.jsonl")
    icons = {"rewrite": "✏️", "scope_resolution": "🎯", "retrieval": "🔎", "context": "📥", "model_call": "🤖",
             "tool_call": "🛠️", "validation": "✅", "error": "⛔", "final": "🏁"}
    for r in tr:
        lat = f"{r['latency_ms']/1000:.1f}s" if r.get("latency_ms") is not None else ""
        tok = f" · tok {r['tokens_in']}/{r['tokens_out']}" if r.get("tokens_in") is not None else ""
        title = (f"{r['step']}. {icons.get(r['kind'], '•')} {r['kind']}" + (f" · {r['tool']}" if r.get("tool") else "")
                 + (f" · {r.get('label')}" if r.get("label") else "") + f" · {lat}{tok}"
                 + (f" · parent {r['parent_step']}" if r.get("parent_step") else "") + (" · ⚠️ " + str(r["error"])[:80] if r.get("error") else ""))
        with st.expander(title):
            full = full_step(r)
            if r["kind"] == "retrieval":
                try:
                    rows = json.loads(r["output"]) if isinstance(r["output"], str) else r["output"]
                    st.write("query/args:", r["input"])
                    st.dataframe([{"chunk_id": x["chunk_id"], "file": x["file"], "location": x["location"],
                                   "found_by": ", ".join(x.get("found_by") or []), "fused": x.get("fused"),
                                   "scores": json.dumps(x.get("scores"))} for x in rows], width="stretch")
                except Exception:
                    st.code(r["output"])
            elif r["kind"] == "model_call":
                st.write(f"model `{r.get('model')}` @ {r.get('server')} · prompt version `{r.get('prompt_version')}`")
                src = full["input"] if full else r["input"]
                st.markdown("**Prompt sent**")
                st.code(json.dumps(src, indent=1, ensure_ascii=False)[:20000] if not isinstance(src, str) else src[:20000], language="json")
                st.markdown("**Raw output**")
                out = full["output"] if full else r["output"]
                st.code(json.dumps(out, indent=1, ensure_ascii=False) if not isinstance(out, str) else out, language="json")
            else:
                st.markdown("**input**")
                st.code(r["input"] if isinstance(r["input"], str) else json.dumps(r["input"]), language="json")
                st.markdown("**output**")
                st.code(r["output"] if isinstance(r["output"], str) else json.dumps(r["output"]), language="json")
                if r.get("full_result"):
                    st.caption(f"full result: {r['full_result']}")


def save_feedback(entry: dict):
    FEEDBACK.parent.mkdir(parents=True, exist_ok=True)
    with FEEDBACK.open("a") as f:
        f.write(json.dumps({**entry, "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z")}, ensure_ascii=False) + "\n")


# ---------------- pages ----------------
cfg = LLMConfig()
st.sidebar.markdown(f"**Model** `{cfg.model}`  \n**Server** {cfg.base_url}")
page = st.sidebar.radio("Page", ["Chat", "Task", "Runs", "Compare", "Evals & parse report"])

if page == "Chat":
    from qr.agent.qa import ask
    scope = st.sidebar.selectbox("Solicitation", ["all"] + SOLS)
    if st.sidebar.button("New chat"):
        st.session_state.chat = []
    st.session_state.setdefault("chat", [])
    for i, turn in enumerate(st.session_state.chat):
        with st.chat_message("user"):
            st.write(turn["question"])
        with st.chat_message("assistant"):
            r = turn["result"]
            badge = {"answered": "🟢 answered", "not_found": "🟡 documents don't say", "declined": "🔴 declined"}.get(r["status"], r["status"])
            st.markdown(f"{badge} — {r['answer']}")
            st.caption(f"model `{r['model']}` @ {r['server']} · {r['seconds']} s · run `{r['run_id']}` · why: {r.get('decision_reason')}")
            if r.get("rewritten"):
                st.caption(f"question rewritten as: {r['rewritten']}")
            for j, c in enumerate(r.get("citations", []), 1):
                with st.expander(f"[{j}] {c['solicitation']}/{c['file'].split('/')[-1]} — {c['location']}"):
                    show_source(c, f"{i}-{j}")
            for c in r.get("failed_citations", []):
                st.warning(f"failed citation {c['chunk_id']}: {c['reason']} — quote: {c['quote'][:120]}")
            if r["status"] != "answered":
                st.markdown("**What was searched:** " + "; ".join(f"`{s['query']}` in {s['solicitation']} ({s['results']} results)"
                                                                 for s in r.get("searched", [])))
            with st.expander("show steps"):
                show_steps(r["run_id"])
            c1, c2, c3 = st.columns([1, 1, 4])
            corr = c3.text_input("correction (optional)", key=f"corr{i}")
            if c1.button("👍 right", key=f"ok{i}"):
                save_feedback({"run_id": r["run_id"], "question": turn["question"], "answer": r["answer"], "verdict": "right"})
                st.toast("saved to evals/feedback/corrections.jsonl")
            if c2.button("👎 wrong", key=f"bad{i}"):
                save_feedback({"run_id": r["run_id"], "question": turn["question"], "answer": r["answer"], "verdict": "wrong",
                               "correction": corr, "scope": scope})
                st.toast("saved to evals/feedback/corrections.jsonl")
    q = st.chat_input("Ask about the solicitations")
    if q:
        hist = [{"question": t["question"], "answer": t["result"]["answer"]} for t in st.session_state.chat]
        live = st.empty()
        steps = []

        def on_step(rec):
            steps.append(f"{rec['step']}. {rec['kind']} {rec.get('tool') or rec.get('label') or ''}")
            live.info("working… " + " → ".join(steps[-6:]))
        with st.spinner("thinking (local model; ~1-5 min)…"):
            res = ask(q, scope=scope, history=hist or None, listener=on_step)
        st.session_state.chat.append({"question": q, "result": res})
        st.rerun()

elif page == "Task":
    from qr.agent.task import run_task
    sol = st.selectbox("Solicitation", SOLS)
    if st.button("▶ Run quote-readiness task"):
        live = st.container()
        with st.status("running (local model; ~10-30 min)…", expanded=True) as stat:
            def on_step(rec):
                stat.write(f"{rec['step']}. {rec['kind']} · {rec.get('tool') or rec.get('label') or ''}"
                           + (f" · {rec['latency_ms']/1000:.0f}s" if rec.get('latency_ms') else "") + (f" · ⚠️ {rec['error']}" if rec.get('error') else ""))
            res = run_task(sol, listener=on_step)
            stat.update(label=f"done: {res['status']}", state="complete")
        st.session_state.last_task = res["run_id"]
    out = ROOT / "outputs" / sol / "task.json"
    if out.exists():
        res = json.loads(out.read_text())
        st.subheader(f"Latest package for {sol}: {res['status']} (run {res['run_id']})")
        if (ROOT / "outputs" / sol / "task.pdf").exists():
            st.download_button("⬇ Download PDF", (ROOT / "outputs" / sol / "task.pdf").read_bytes(), f"{sol}_quote_readiness.pdf")
        st.markdown("### Intake sheet")
        for f, v in res["intake"].items():
            with st.expander(f"{f}: {str(v.get('value'))[:120]}" + ("  🔁 replaced" if v.get("replaced") else "")
                             + ("  ⚠️ missing" if v.get("missing") else "")):
                st.write(v.get("value"))
                if v.get("note"):
                    st.caption("note: " + v["note"])
                if v.get("replaced"):
                    st.warning(f"replaced value: {v['replaced'].get('old_value')} — {v['replaced'].get('sources')}")
                for k, s in enumerate(v.get("sources", [])):
                    show_source({**s, "solicitation": sol}, f"t{f}{k}")
        for title, items in (("Conflicts", res["conflicts"]), ("Gaps", res["gaps"])):
            st.markdown(f"### {title} ({len(items)})")
            for x in items:
                st.markdown(f"- **{x['description']}**" + (f"  \n  _draft question:_ {x['question']}" if x.get("question") else ""))
                for k, s in enumerate(x.get("sides", [])):
                    with st.expander(f"source: {s['file']} — {s['location']}"):
                        show_source({**s, "solicitation": sol}, f"i{k}")
        with st.expander("show steps"):
            show_steps(res["run_id"])

elif page == "Runs":
    metas = []
    for d in sorted(RUNS_DIR.iterdir(), reverse=True) if RUNS_DIR.exists() else []:
        m = load_meta(d.name)
        if m:
            metas.append({"run_id": d.name, "type": m.get("run_type"), "what": m.get("question") or m.get("solicitation"),
                          "status": m.get("status"), "steps": m.get("steps"), "tool_errors": m.get("tool_errors"),
                          "repeated_calls": m.get("repeated_calls"), "seconds": m.get("seconds"),
                          "tokens_in": m.get("tokens_in"), "tokens_out": m.get("tokens_out"), "model": m.get("model"),
                          "prompt": m.get("prompt_version")})
    st.dataframe(metas, width="stretch")
    rid = st.selectbox("Open run", [m["run_id"] for m in metas])
    if rid:
        p = RUNS_DIR / rid / "result.json"
        if p.exists():
            with st.expander("result"):
                st.json(json.loads(p.read_text()))
        show_steps(rid)

elif page == "Compare":
    runs = [d.name for d in sorted(RUNS_DIR.iterdir(), reverse=True) if (d / "meta.json").exists()]
    tasks = [r for r in runs if load_meta(r).get("run_type") == "task"] or runs
    c1, c2 = st.columns(2)
    a = c1.selectbox("Run A", tasks, key="a")
    b = c2.selectbox("Run B", tasks, index=min(1, len(tasks) - 1), key="b")
    for col, rid in ((c1, a), (c2, b)):
        m = load_meta(rid)
        col.json({k: m.get(k) for k in ("solicitation", "question", "status", "steps", "seconds", "tokens_in", "tokens_out",
                                        "tool_errors", "repeated_calls", "model", "prompt_version")})
    ra, rb = (json.loads((RUNS_DIR / r / "result.json").read_text()) if (RUNS_DIR / r / "result.json").exists() else {} for r in (a, b))
    if ra.get("intake") and rb.get("intake"):
        rows = []
        for f in ra["intake"]:
            va, vb = ra["intake"][f].get("value"), rb["intake"].get(f, {}).get("value")
            rows.append({"field": f, "same": json.dumps(va, sort_keys=True) == json.dumps(vb, sort_keys=True),
                         "A": str(va)[:150], "B": str(vb)[:150]})
        st.dataframe(rows, width="stretch")
        st.write({"A conflicts/gaps": (len(ra["conflicts"]), len(ra["gaps"])), "B conflicts/gaps": (len(rb["conflicts"]), len(rb["gaps"]))})

else:
    res_dir = ROOT / "evals" / "results"
    dirs = sorted(res_dir.iterdir(), reverse=True) if res_dir.exists() else []
    if dirs:
        pick = st.selectbox("Eval result", [d.name for d in dirs])
        md = res_dir / pick / "summary.md"
        st.markdown(md.read_text() if md.exists() else "(no summary)")
    if FEEDBACK.exists():
        with st.expander("Saved corrections (evals/feedback/corrections.jsonl)"):
            st.code(FEEDBACK.read_text()[-5000:])
    st.markdown("---")
    pr = PARSED_DIR / "parse_report.md"
    st.markdown(pr.read_text() if pr.exists() else "no parse report; run `python -m qr parse`")
