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

    a = ap.parse_args(argv)
    if a.cmd == "parse":
        from .parse.run import parse_all
        summary = parse_all(a.data, a.out, a.only, verify=not a.no_verify, workers=a.workers)
        print(json.dumps(summary, indent=1))
        print(f"-> {a.out / 'chunks.jsonl'}\n-> {a.out / 'parse_report.md'}")


if __name__ == "__main__":
    main()
