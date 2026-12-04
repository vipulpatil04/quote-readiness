"""Single command-line entry point: `python -m qr <command>`. The UI and evals call the same functions."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="qr", description="Quote-readiness system")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("parse", help="parse every file in data/ into parsed/chunks.jsonl + parse report")
    p.add_argument("--data", type=Path, default=ROOT / "data")
    p.add_argument("--out", type=Path, default=ROOT / "parsed")
    p.add_argument("--only", nargs="*", help="solicitation folder names to parse")
    p.add_argument("--no-verify", action="store_true", help="skip the OCR spot check of text-layer pages")
    p.add_argument("--workers", type=int, default=4)

    p.add_argument("--no-index", action="store_true", help="skip building the search index afterwards")

    sub.add_parser("index", help="(re)build the hybrid search index from parsed/chunks.jsonl")

    p = sub.add_parser("ask", help="ask a question; answer with citations, trace in runs/<run_id>/")
    p.add_argument("question")
    p.add_argument("--sol", default="all", help="solicitation folder name, or 'all'")
    p.add_argument("--max-steps", type=int, default=8)
    p.add_argument("--json", action="store_true", help="print the full result as JSON")

    p = sub.add_parser("task", help="quote-readiness package (intake, conflicts, questions, PDF) for solicitation(s)")
    p.add_argument("sols", nargs="*", help="solicitation folder names (default: all 8)")
    p.add_argument("--max-steps", type=int, default=20)
    p.add_argument("--repeat", type=int, default=1)

    sub.add_parser("eval-task", help="score task runs vs evals/cases/task_expected/, repeat spread, completion table")

    p = sub.add_parser("ui", help="start the local chat interface at http://localhost:8501")
    p.add_argument("--port", type=int, default=8501)

    p = sub.add_parser("eval", help="run eval cases and save scored results to evals/results/")
    p.add_argument("--set", default="qa_examples.jsonl", help="case file in evals/cases/")
    p.add_argument("--only", nargs="*", help="case ids")
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--scope", default="all")

    a = ap.parse_args(argv)
    if a.cmd == "eval-task":
        from .evals.task_score import run_task_evals
        run_task_evals()
        return
    if a.cmd == "ui":
        import subprocess
        import sys
        print(f"open http://localhost:{a.port}")
        subprocess.run([sys.executable, "-m", "streamlit", "run", str(ROOT / "qr" / "ui" / "app.py"),
                        "--server.port", str(a.port), "--server.address", "127.0.0.1",
                        "--browser.gatherUsageStats", "false", "--server.headless", "true"])
        return
    if a.cmd == "task":
        from .agent.task import run_task
        from .config import DATA_DIR
        sols = a.sols or sorted(p.name for p in DATA_DIR.iterdir() if p.is_dir())
        for _ in range(a.repeat):
            for s in sols:
                try:
                    r = run_task(s, max_steps=a.max_steps)
                    st = r["stats"]
                    print(f"{s}: {r['status']} fields {st['fields_recorded']}/{st['fields_total']} conflicts {len(r['conflicts'])} "
                          f"gaps {len(r['gaps'])} steps {st['steps']} tool_errors {st['tool_errors']} repeated {st['repeated_calls']} "
                          f"tokens {st['tokens_in']}/{st['tokens_out']} {r['seconds']} s -> outputs/{s}/task.pdf (run {r['run_id']})", flush=True)
                except Exception as e:
                    print(f"{s}: CRASH {type(e).__name__}: {e}", flush=True)
        return
    if a.cmd == "eval":
        from .evals.run import run_qa
        run_qa(a.set, a.only, a.scope, a.repeat)
        return
    if a.cmd == "parse":
        from .parse.run import parse_all
        summary = parse_all(a.data, a.out, a.only, verify=not a.no_verify, workers=a.workers)
        print(json.dumps(summary, indent=1))
        print(f"-> {a.out / 'chunks.jsonl'}\n-> {a.out / 'parse_report.md'}")
        if not a.no_index and not a.only:
            from .retrieve.index import Index
            print("building search index (embeddings) ...")
            print(Index.build(a.out))
    elif a.cmd == "index":
        from .retrieve.index import Index
        print(Index.build())
    elif a.cmd == "ask":
        from .agent.qa import ask
        r = ask(a.question, scope=a.sol, max_steps=a.max_steps)
        if a.json:
            print(json.dumps(r, indent=1, ensure_ascii=False))
            return
        print(f"\n[{r['status']}] {r['answer']}\n")
        for i, c in enumerate(r.get("citations", []), 1):
            print(f"  [{i}] {c['solicitation']}/{c['file']} — {c['location']} ({c['match']})\n      \"{c['quote']}\"")
        for c in r.get("failed_citations", []):
            print(f"  [x] failed citation {c['chunk_id']}: {c['reason']}")
        print(f"\nwhy: {r.get('decision_reason')}\nmodel: {r['model']} @ {r['server']}  |  {r['seconds']} s  |  "
              f"trace: runs/{r['run_id']}/trace.jsonl")


if __name__ == "__main__":
    main()
