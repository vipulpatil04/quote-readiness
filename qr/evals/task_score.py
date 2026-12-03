"""Score a quote-readiness task output against a hand-written expected file (evals/cases/task_expected/<sol>.json).

Expected file:
{
  "solicitation": "...", "checked_by_human": true,
  "fields": { "<field>": {"any_of": ["acceptable substring", ...]}  |  {"null": true}  |  {"all_of": [[alt, alt], [alt]]} },
  "issues": [ {"id": "C1", "kind": "conflict|gap", "match_any": ["keyword", ...], "note": "what a rep must see"} ]
}

Fields: right = value matches; wrong = value given but does not match; missing = expected a value, got null/none.
For {"null": true} the right answer is null (the package does not say); a value there counts as wrong.
Issues: found = some reported conflict/gap mentions any of its keywords; missed otherwise; every reported issue that
matches no expected issue counts as raised wrongly (false positive).
"""
from __future__ import annotations

import json
from pathlib import Path

from ..config import ROOT

EXPECTED_DIR = ROOT / "evals" / "cases" / "task_expected"


def _text(v) -> str:
    return (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)).lower() if v is not None else ""


def score_task(result: dict, expected: dict) -> dict:
    per_field, right, wrong, missing = {}, 0, 0, 0
    for f, exp in expected["fields"].items():
        v = (result["intake"].get(f) or {}).get("value")
        t = _text(v)
        empty = v in (None, "", [], {})
        if exp.get("null"):
            ok = empty
            verdict = "right" if ok else "wrong"
        elif empty:
            verdict = "missing"
        elif "all_of" in exp:
            verdict = "right" if all(any(a.lower() in t for a in g) for g in exp["all_of"]) else "wrong"
        else:
            verdict = "right" if any(a.lower() in t for a in exp.get("any_of", [])) else "wrong"
        right += verdict == "right"
        wrong += verdict == "wrong"
        missing += verdict == "missing"
        per_field[f] = {"verdict": verdict, "got": str(v)[:200]}
    reported = result.get("conflicts", []) + result.get("gaps", [])
    used = set()
    found, missed = [], []
    for e in expected.get("issues", []):
        hit = None
        for i, r in enumerate(reported):
            txt = _text(r.get("description")) + " " + _text(r.get("field")) + " " + _text(r.get("question"))
            if any(k.lower() in txt for k in e["match_any"]):
                hit = i
                break
        if hit is None:
            missed.append(e["id"])
        else:
            found.append(e["id"])
            used.add(hit)
    false_pos = [r.get("description") for i, r in enumerate(reported) if i not in used]
    n = len(expected["fields"])
    ne = len(expected.get("issues", []))
    return {"solicitation": expected["solicitation"], "checked_by_human": expected.get("checked_by_human", False),
            "run_id": result.get("run_id"), "status": result.get("status"),
            "fields": {"right": right, "wrong": wrong, "missing": missing, "total": n,
                       "accuracy": round(right / n, 3) if n else None},
            "issues": {"found": found, "missed": missed, "raised_wrongly": false_pos,
                       "recall": round(len(found) / ne, 3) if ne else None,
                       "precision": round(len(found) / (len(found) + len(false_pos)), 3) if (found or false_pos) else None},
            "per_field": per_field}


def score_run_dir(run_dir: Path) -> dict | None:
    res = json.loads((run_dir / "result.json").read_text())
    exp_p = EXPECTED_DIR / f"{res['solicitation']}.json"
    if not exp_p.exists():
        return None
    return score_task(res, json.loads(exp_p.read_text()))


def run_task_evals() -> dict:
    """Score every task run that has an expected file; report per-run scores, spread across repeats, and the
    completion table (latest run per solicitation). Saves evals/results/<stamp>_task/."""
    import statistics
    import time

    from ..config import RUNS_DIR
    from .run import RESULTS_DIR, _git_commit
    runs = []
    for d in sorted(RUNS_DIR.iterdir()):
        mp = d / "meta.json"
        if not mp.exists():
            continue
        m = json.loads(mp.read_text())
        if m.get("run_type") == "task" and (d / "result.json").exists():
            runs.append((d, m))
    scored = []
    for d, m in runs:
        s = score_run_dir(d)
        if s:
            s.update(prompt_version=m.get("prompt_version"), model=m.get("model"), seconds=m.get("seconds"))
            scored.append(s)
    # spread across repeated runs of the same solicitation with the same model + prompt version
    spread = {}
    for s in scored:
        spread.setdefault((s["solicitation"], s["model"], s["prompt_version"]), []).append(s)
    variance = []
    for (sol, model, pv), ss in spread.items():
        acc = [x["fields"]["accuracy"] for x in ss]
        rec = [x["issues"]["recall"] for x in ss if x["issues"]["recall"] is not None]
        variance.append({"solicitation": sol, "model": model, "prompt_version": pv, "runs": len(ss),
                         "field_accuracy": acc, "field_acc_mean": round(statistics.mean(acc), 3),
                         "field_acc_range": round(max(acc) - min(acc), 3),
                         "issue_recall": rec, "false_issues": [len(x["issues"]["raised_wrongly"]) for x in ss]})
    latest = {}
    for d, m in runs:
        latest[m["solicitation"]] = (d, m)
    completion = []
    for sol, (d, m) in sorted(latest.items()):
        r = json.loads((d / "result.json").read_text())
        completion.append({"solicitation": sol, "run_id": d.name, "status": m.get("status"), "steps": m.get("steps"),
                           "tool_errors": m.get("tool_errors"), "repeated_calls": m.get("repeated_calls"),
                           "seconds": m.get("seconds"), "tokens_in": m.get("tokens_in"), "tokens_out": m.get("tokens_out"),
                           "fields_recorded": r["stats"]["fields_recorded"], "conflicts": len(r["conflicts"]),
                           "gaps": len(r["gaps"]), "reason": (m.get("reason") or "")[:120]})
    out = RESULTS_DIR / (time.strftime("%Y%m%d-%H%M%S") + "_task")
    out.mkdir(parents=True, exist_ok=True)
    meta = {"date": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "git": _git_commit()}
    (out / "summary.json").write_text(json.dumps({"meta": meta, "scored": scored, "variance": variance,
                                                  "completion": completion}, indent=1, default=str))
    L = ["# Task eval", "", f"{meta['date']} · git `{meta['git']}`", "",
         "## Scores against hand-written expectations", "",
         "| solicitation | hand-checked | run | prompt | status | fields right/wrong/missing | field acc | issues found | missed | raised wrongly |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for s in scored:
        f, i = s["fields"], s["issues"]
        L.append(f"| {s['solicitation']} | {'yes' if s['checked_by_human'] else 'no (AI-drafted)'} | {s['run_id']} | {s['prompt_version']} | "
                 f"{s['status']} | {f['right']}/{f['wrong']}/{f['missing']} of {f['total']} | {f['accuracy']:.0%} | "
                 f"{', '.join(i['found']) or '-'} | {', '.join(i['missed']) or '-'} | {len(i['raised_wrongly'])} |")
    L += ["", "## Spread across repeated runs", "", "| solicitation | prompt | runs | field accuracy per run | range | issue recall | false issues |", "|---|---|---|---|---|---|---|"]
    for v in variance:
        L.append(f"| {v['solicitation']} | {v['prompt_version']} | {v['runs']} | {v['field_accuracy']} | {v['field_acc_range']} | {v['issue_recall']} | {v['false_issues']} |")
    L += ["", "## Completion (latest run per solicitation)", "",
          "| solicitation | status | steps | tool errors | repeated calls | time s | tokens in/out | fields | conflicts | gaps | reason |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in completion:
        L.append(f"| {c['solicitation']} | {c['status']} | {c['steps']} | {c['tool_errors']} | {c['repeated_calls']} | {c['seconds']} | "
                 f"{c['tokens_in']}/{c['tokens_out']} | {c['fields_recorded']}/24 | {c['conflicts']} | {c['gaps']} | {c['reason']} |")
    (out / "summary.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    print(f"-> {out}")
    return {"dir": str(out), "variance": variance, "completion": completion}
