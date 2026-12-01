"""Eval runner: runs QA cases through the same `ask()` the CLI and UI use, scores them, and saves results with
model, settings, prompt version, git commit and date under evals/results/<stamp>_<set>/.

QA scoring (deterministic, no judge model):
- status: expected answered vs not_found (an unanswerable question must be declined or not_found)
- facts: each must_include group is a list of acceptable alternatives; score = groups matched / groups
- forbidden: any must_not_include string in the answer is a hallucination flag
- sources: share of expected source files that appear among the verified citations (file basename match)
- correct = status ok AND all fact groups matched AND no forbidden string
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from ..config import ROOT, LLMConfig

CASES_DIR = ROOT / "evals" / "cases"
RESULTS_DIR = ROOT / "evals" / "results"


def _git_commit() -> str:
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "qr"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        return sha + ("+dirty" if dirty else "")
    except Exception:
        return "unknown"


def score_qa(case: dict, res: dict) -> dict:
    ans = (res.get("answer") or "")
    low = ans.lower()
    status = res.get("status")
    if case["expect"] == "not_found":
        status_ok = status in ("not_found", "declined")
    else:
        status_ok = status == "answered"
    groups = case.get("must_include", [])
    matched = [any(alt.lower() in low for alt in g) for g in groups]
    forbidden = [s for s in case.get("must_not_include", []) if s.lower() in low]
    cited = {c["file"].split("/")[-1] for c in res.get("citations", [])}
    exp_src = case.get("source_files", [])
    src_hit = [f for f in exp_src if f in cited]
    facts = sum(matched) / len(groups) if groups else 1.0
    return {
        "status_ok": status_ok,
        "facts": round(facts, 3),
        "missing_facts": [g for g, m in zip(groups, matched) if not m],
        "forbidden_found": forbidden,
        "source_recall": round(len(src_hit) / len(exp_src), 3) if exp_src else None,
        "citations_verified": len(res.get("citations", [])),
        "citations_failed": len(res.get("failed_citations", [])),
        "correct": bool(status_ok and facts == 1.0 and not forbidden),
    }


def run_qa(case_file: str = "qa_examples.jsonl", only: list[str] | None = None, scope: str = "all",
           repeat: int = 1, max_steps: int = 8) -> dict:
    from ..agent.qa import ask
    from ..llm import LLM
    cases = [json.loads(l) for l in (CASES_DIR / case_file).open() if l.strip()]
    if only:
        cases = [c for c in cases if c["id"] in only]
    llm = LLM(LLMConfig())
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out = RESULTS_DIR / f"{stamp}_{Path(case_file).stem}"
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for rep in range(repeat):
        for c in cases:
            t0 = time.time()
            try:
                res = ask(c["question"], scope=c.get("scope", scope), llm=llm, max_steps=max_steps)
                err = None
            except Exception as e:  # a crash is a result, not a reason to stop the eval
                res, err = {"status": "error", "answer": "", "citations": []}, f"{type(e).__name__}: {e}"
            s = score_qa(c, res)
            row = {"id": c["id"], "type": c.get("type"), "repeat": rep, "checked_by_human": c.get("checked_by_human", False),
                   "run_id": res.get("run_id"), "status": res.get("status"), "answer": res.get("answer"),
                   "seconds": round(time.time() - t0, 1), "error": err, **s}
            meta = _run_meta(res.get("run_id"))
            row.update({k: meta.get(k) for k in ("steps", "tokens_in", "tokens_out", "tool_errors", "repeated_calls")})
            rows.append(row)
            print(f"[{rep}] {c['id']:4} {'PASS' if s['correct'] else 'FAIL'} status={res.get('status'):10} facts={s['facts']:.2f} "
                  f"src={s['source_recall']} {row['seconds']:6.1f}s  {(res.get('answer') or '')[:90]!r}", flush=True)
            (out / "rows.jsonl").open("a").write(json.dumps(row, ensure_ascii=False) + "\n")
    summary = _summarize(rows)
    meta = {"set": case_file, "date": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "git": _git_commit(),
            "llm": llm.cfg.public(), "scope": scope, "repeat": repeat, "max_steps": max_steps,
            "prompt_version": __import__("qr.agent.prompts", fromlist=["PROMPT_VERSION"]).PROMPT_VERSION}
    (out / "summary.json").write_text(json.dumps({"meta": meta, "summary": summary}, indent=1))
    (out / "summary.md").write_text(_md(meta, summary, rows))
    print(json.dumps(summary, indent=1))
    print(f"-> {out}")
    return {"meta": meta, "summary": summary, "dir": str(out)}


def _run_meta(run_id):
    if not run_id:
        return {}
    p = ROOT / "runs" / run_id / "meta.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _summarize(rows: list[dict]) -> dict:
    def agg(rs):
        if not rs:
            return None
        n = len(rs)
        return {"n": n, "accuracy": round(sum(r["correct"] for r in rs) / n, 3),
                "status_ok": round(sum(r["status_ok"] for r in rs) / n, 3),
                "facts": round(sum(r["facts"] for r in rs) / n, 3),
                "source_recall": round(sum(r["source_recall"] for r in rs if r["source_recall"] is not None) /
                                       max(1, sum(r["source_recall"] is not None for r in rs)), 3),
                "mean_seconds": round(sum(r["seconds"] for r in rs) / n, 1),
                "errors": sum(bool(r["error"]) for r in rs)}
    by_type = {}
    for r in rows:
        by_type.setdefault(r["type"], []).append(r)
    return {"all": agg(rows), "hand_checked": agg([r for r in rows if r["checked_by_human"]]),
            "not_hand_checked": agg([r for r in rows if not r["checked_by_human"]]),
            "by_type": {k: agg(v) for k, v in by_type.items()}}


def _md(meta, summary, rows) -> str:
    a = summary["all"]
    L = [f"# QA eval: {meta['set']}", "",
         f"{meta['date']} · model `{meta['llm']['model']}` @ {meta['llm']['base_url']} · temp {meta['llm']['temperature']} · "
         f"prompt `{meta['prompt_version']}` · git `{meta['git']}` · scope `{meta['scope']}` · repeat {meta['repeat']}", "",
         f"**Accuracy {a['accuracy']:.0%}** ({a['n']} runs) · status ok {a['status_ok']:.0%} · facts {a['facts']:.0%} · "
         f"source recall {a['source_recall']:.0%} · mean {a['mean_seconds']} s/question", "",
         f"Hand-checked cases: {summary['hand_checked'] or 'none yet'}", "",
         "| id | type | pass | status | facts | sources | s | steps | tokens in/out | answer |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['id']} | {r['type']} | {'✅' if r['correct'] else '❌'} | {r['status']} | {r['facts']:.2f} | "
                 f"{r['source_recall']} | {r['seconds']} | {r.get('steps')} | {r.get('tokens_in')}/{r.get('tokens_out')} | "
                 f"{(r['answer'] or '')[:120].replace('|', '/')} |")
    return "\n".join(L) + "\n"
