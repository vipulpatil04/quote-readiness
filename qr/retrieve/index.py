"""Hybrid retrieval over parsed chunks: BM25 (exact terms: part numbers, CLINs, clause numbers) + embeddings
(paraphrase), fused with reciprocal rank fusion. Built once after parsing and stored in parsed/index/.

Each result records which method(s) found it, its rank/score in each, and the fused score, so the step view
can show why a passage was retrieved.
"""
from __future__ import annotations

import json
import math
import re
import time
from collections import Counter
from pathlib import Path

import numpy as np

from ..config import PARSED_DIR, EmbedConfig
from ..llm import Embedder

INDEX_VERSION = "idx-v2"
_TOK = re.compile(r"[a-z0-9]+(?:[.\-/][a-z0-9]+)*")


def tokenize(text: str) -> list[str]:
    toks = _TOK.findall(text.lower())
    out = []
    for t in toks:
        out.append(t)
        if re.search(r"[.\-/]", t):          # "c8375-e-g2" also indexed as parts
            out += [p for p in re.split(r"[.\-/]", t) if p]
    return out


# Rep vocabulary -> solicitation vocabulary. Found by evals: "where do we send our quote" missed
# "Quotes must be submitted to ..." (E6). Applied to BM25 query terms only; kept small and explicit.
SYNONYMS = {
    "send": ["submit", "submitted", "submission", "email"], "sent": ["submitted"],
    "due": ["deadline", "submitted", "offers", "closing"], "deadline": ["due", "closing"],
    "quote": ["quotes", "quotation", "offer", "offers"], "quotes": ["quote", "quotation", "offers"],
    "mail": ["mailed", "hard", "copy", "copies"], "storage": ["ssd", "drive", "capacity"],
    "ram": ["memory"], "warranty": ["support", "service"], "buy": ["purchase", "acquisition"],
    "deliver": ["delivery", "ship", "shipped"], "ship": ["delivery", "deliver"],
    "questions": ["inquiries", "rfi", "question"], "visit": ["site", "walk"],
}


def expand(tokens: list[str]) -> list[str]:
    out = list(tokens)
    for t in tokens:
        out += SYNONYMS.get(t, [])
    return out


def index_text(c: dict) -> str:
    """What gets indexed: the chunk plus its origin, so 'BOM', 'cost worksheet', 'notice' match too."""
    fname = c["file"].split("/")[-1]
    return f"{c['solicitation']} | {fname} | {c.get('location_str', '')}\n{c['text']}"


class BM25:
    def __init__(self, docs: list[list[str]], k1=1.4, b=0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(d) for d in docs]
        self.len = np.array([len(d) for d in docs], dtype=float)
        self.avg = float(self.len.mean()) if len(docs) else 0.0
        df = Counter(t for d in self.tf for t in d)
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, q: list[str]) -> np.ndarray:
        s = np.zeros(len(self.tf))
        for i, tf in enumerate(self.tf):
            norm = self.k1 * (1 - self.b + self.b * self.len[i] / self.avg)
            for t in q:
                f = tf.get(t)
                if f:
                    s[i] += self.idf[t] * f * (self.k1 + 1) / (f + norm)
        return s


class Index:
    def __init__(self, chunks: list[dict], vectors: np.ndarray | None, meta: dict):
        self.chunks = chunks
        self.by_id = {c["id"]: i for i, c in enumerate(chunks)}
        self.vectors = vectors
        self.meta = meta
        self.bm25 = BM25([tokenize(index_text(c)) for c in chunks])
        self.embedder = Embedder()

    # ---------- build / load ----------
    @classmethod
    def build(cls, parsed_dir: Path = PARSED_DIR) -> dict:
        t0 = time.time()
        chunks = [json.loads(l) for l in (parsed_dir / "chunks.jsonl").open()]
        emb = Embedder()
        vecs = np.array(emb.embed([index_text(c) for c in chunks]), dtype=np.float32)
        vecs /= np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9
        out = parsed_dir / "index"
        out.mkdir(exist_ok=True)
        np.save(out / "vectors.npy", vecs)
        meta = {"index_version": INDEX_VERSION, "embed_model": EmbedConfig().model, "chunks": len(chunks),
                "dims": int(vecs.shape[1]), "seconds": round(time.time() - t0, 1),
                "ids": [c["id"] for c in chunks]}
        (out / "meta.json").write_text(json.dumps(meta))
        return {k: v for k, v in meta.items() if k != "ids"}

    @classmethod
    def load(cls, parsed_dir: Path = PARSED_DIR) -> "Index":
        chunks = [json.loads(l) for l in (parsed_dir / "chunks.jsonl").open()]
        idx = parsed_dir / "index"
        vecs, meta = None, {"warning": "no vector index; BM25 only"}
        if (idx / "vectors.npy").exists():
            meta = json.loads((idx / "meta.json").read_text())
            if meta.get("ids") == [c["id"] for c in chunks]:
                vecs = np.load(idx / "vectors.npy")
            else:
                meta = {"warning": "vector index is stale (chunks changed); run `python -m qr index`. BM25 only"}
        return cls(chunks, vecs, meta)

    # ---------- search ----------
    def search(self, query: str, solicitation: str | None = None, k: int = 8, pool: int = 40,
               kinds: list[str] | None = None) -> list[dict]:
        mask = np.array([(solicitation in (None, "", "all") or c["solicitation"] == solicitation)
                         and (not kinds or c["kind"] in kinds) for c in self.chunks])
        if not mask.any():
            return []
        cand = {}
        # exact identifiers (part numbers, line/CLIN numbers, clause numbers): fusion would dilute BM25's
        # strong signal on these, so they get their own ranked list
        ids = [t for t in _TOK.findall(query.lower()) if re.search(r"\d", t) and (len(t) >= 3 or re.search(r"[.\-/]", t))]
        if ids:
            hits = []
            for i, c in enumerate(self.chunks):
                if mask[i]:
                    toks = set(_TOK.findall(c["text"].lower()))
                    n = sum(t in toks for t in ids)
                    if n:
                        hits.append((n, -len(c["text"]), i))   # more ids matched, then shorter (row > table)
            for r, (n, _, i) in enumerate(sorted(hits, reverse=True)[:pool]):
                cand.setdefault(i, {})["exact_id"] = {"rank": r + 1, "score": n, "ids": ids}
        bm = self.bm25.scores(expand(tokenize(query)))
        bm[~mask] = -1
        for r, i in enumerate(np.argsort(-bm)[:pool]):
            if bm[i] <= 0:
                break
            cand.setdefault(int(i), {})["bm25"] = {"rank": r + 1, "score": round(float(bm[i]), 3)}
        if self.vectors is not None:
            try:
                q = np.array(self.embedder.embed([query], is_query=True)[0], dtype=np.float32)
                q /= np.linalg.norm(q) + 1e-9
                sim = self.vectors @ q
                sim[~mask] = -2
                for r, i in enumerate(np.argsort(-sim)[:pool]):
                    cand.setdefault(int(i), {})["vector"] = {"rank": r + 1, "score": round(float(sim[i]), 3)}
            except Exception as e:  # embedder down: degrade to BM25 and say so
                cand.setdefault(-1, {})["error"] = f"vector search failed: {e}"
        cand.pop(-1, None)
        results = []
        for i, m in cand.items():
            rrf = sum(1 / (60 + v["rank"]) for k_, v in m.items() if isinstance(v, dict))
            c = self.chunks[i]
            results.append({"chunk_id": c["id"], "solicitation": c["solicitation"], "file": c["file"],
                            "location": c["location_str"], "kind": c["kind"], "method_parse": c["method"],
                            "found_by": sorted(m), "scores": m, "fused": round(rrf, 5), "text": c["text"]})
        results.sort(key=lambda r: -r["fused"])
        # per-file cap only across all solicitations; inside one package it hid answers (E1: 5 of top 6 from one docx)
        return _diversify(results, k, per_file=max(4, k // 2) if solicitation in (None, "", "all") else k)

    def get(self, chunk_id: str) -> dict | None:
        i = self.by_id.get(chunk_id)
        return None if i is None else self.chunks[i]

    def neighbors(self, chunk_id: str, before: int = 1, after: int = 1) -> list[dict]:
        """Adjacent chunks of the same file (e.g. a table row that continues on the next page)."""
        i = self.by_id.get(chunk_id)
        if i is None:
            return []
        f = self.chunks[i]["file"], self.chunks[i]["solicitation"]
        out = []
        for j in range(max(0, i - before), min(len(self.chunks), i + after + 1)):
            c = self.chunks[j]
            if (c["file"], c["solicitation"]) == f:
                out.append(c)
        return out


def _diversify(results: list[dict], k: int, per_file: int = 4) -> list[dict]:
    """Keep the top-k but at most `per_file` from one file, so one long PDF can't crowd out the spreadsheet."""
    out, count = [], Counter()
    for r in results:
        key = (r["solicitation"], r["file"])
        if count[key] < per_file:
            out.append(r)
            count[key] += 1
        else:
            r["filtered"] = "per-file cap"
        if len(out) >= k:
            break
    return out
