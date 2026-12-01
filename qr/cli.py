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

    p = sub.add_parser("eval", help="run eval cases and save scored results to evals/results/")
    p.add_argument("--set", default="qa_examples.jsonl", help="case file in evals/cases/")
    p.add_argument("--only", nargs="*", help="case ids")
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--scope", default="all")

    a = ap.parse_args(argv)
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
