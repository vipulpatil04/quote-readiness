"""JSONL trace: one record per step, in order, for every run (question or task).

Required fields (README): run_id, step, parent_step, kind, tool, input, output, latency_ms, tokens_in,
tokens_out, model, prompt_version, error. Long inputs/outputs are shortened in the trace; the full value is
written to runs/<run_id>/full/step_<n>.json and the trace record says so.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path

from .config import RUNS_DIR

MAX_FIELD_CHARS = 4000
_SECRET = re.compile(r"(api[_-]?key|authorization|bearer)\W+\S+", re.I)


def _short(v, n=MAX_FIELD_CHARS):
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)
    s = _SECRET.sub(r"\1=[redacted]", s)
    return (s, False) if len(s) <= n else (s[:n] + f"... [truncated {len(s) - n} chars]", True)


class Tracer:
    def __init__(self, run_type: str, meta: dict, prompt_version: str, run_id: str | None = None,
                 runs_dir: Path = RUNS_DIR):
        self.run_id = run_id or time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        self.dir = runs_dir / self.run_id
        (self.dir / "full").mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "trace.jsonl"
        self.prompt_version = prompt_version
        self.step_no = 0
        self.t0 = time.time()
        self.meta = {"run_id": self.run_id, "run_type": run_type, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                     "prompt_version": prompt_version, "status": "running", **meta}
        self._write_meta()
        self.totals = {"steps": 0, "tokens_in": 0, "tokens_out": 0, "tool_errors": 0, "repeated_calls": 0,
                       "model_calls": 0, "tool_calls": 0}
        self.listeners = []   # UI can subscribe to steps as they happen

    def log(self, kind: str, *, tool=None, input=None, output=None, latency_ms=None, tokens_in=None,
            tokens_out=None, model=None, error=None, parent_step=None, extra: dict | None = None) -> int:
        self.step_no += 1
        n = self.step_no
        inp, t1 = _short(input)
        out, t2 = _short(output)
        rec = {"run_id": self.run_id, "step": n, "parent_step": parent_step, "kind": kind, "tool": tool,
               "input": inp, "output": out, "latency_ms": None if latency_ms is None else round(latency_ms, 1),
               "tokens_in": tokens_in, "tokens_out": tokens_out, "model": model,
               "prompt_version": self.prompt_version, "error": error, "ts": round(time.time() - self.t0, 3)}
        if t1 or t2:
            full = self.dir / "full" / f"step_{n}.json"
            full.write_text(json.dumps({"input": input, "output": output}, ensure_ascii=False, default=str, indent=1))
            rec["full_result"] = f"runs/{self.run_id}/full/step_{n}.json"
        if extra:
            rec.update(extra)
        with self.path.open("a") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        t = self.totals
        t["steps"] = n
        t["tokens_in"] += tokens_in or 0
        t["tokens_out"] += tokens_out or 0
        t["model_calls"] += kind == "model_call"
        t["tool_calls"] += kind == "tool_call"
        t["tool_errors"] += bool(error) and kind == "tool_call"
        for cb in self.listeners:
            try:
                cb(rec)
            except Exception:
                pass
        return n

    def finish(self, status: str, result: dict | None = None, reason: str | None = None) -> None:
        self.meta.update(status=status, reason=reason, seconds=round(time.time() - self.t0, 1),
                         finished=time.strftime("%Y-%m-%dT%H:%M:%S%z"), **self.totals)
        self._write_meta()
        if result is not None:
            (self.dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str))

    def _write_meta(self):
        (self.dir / "meta.json").write_text(json.dumps(self.meta, ensure_ascii=False, indent=1, default=str))


def load_trace(run_dir: Path) -> list[dict]:
    p = Path(run_dir) / "trace.jsonl"
    return [json.loads(l) for l in p.open()] if p.exists() else []
