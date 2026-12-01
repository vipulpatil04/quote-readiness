"""Citation check: a cited quote must come from a chunk the model actually saw in this run, and the quote must
appear in that chunk's text (exactly after normalising whitespace/case/punctuation, or with >=85% token coverage
in order, recorded as 'approximate')."""
from __future__ import annotations

import re
from difflib import SequenceMatcher


def _norm(s: str) -> str:
    s = s.lower().replace("’", "'").replace("–", "-").replace("—", "-")
    s = re.sub(r"[|*_`#>\[\]()\"]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def check_quote(quote: str, text: str) -> tuple[str, float]:
    q, t = _norm(quote), _norm(text)
    if not q:
        return "failed", 0.0
    if q in t:
        return "exact", 1.0
    qt, tt = q.split(), t.split()
    m = SequenceMatcher(None, qt, tt, autojunk=False)
    covered = sum(b.size for b in m.get_matching_blocks())
    ratio = covered / len(qt)
    return ("approximate" if ratio >= 0.85 else "failed"), round(ratio, 2)


def verify(citations: list[dict], seen: dict[str, dict]) -> list[dict]:
    """seen: chunk_id -> result dict from tool outputs in this run."""
    out = []
    for c in citations or []:
        cid, quote = str(c.get("chunk_id", "")).strip(), str(c.get("quote", ""))
        src = seen.get(cid)
        if src is None:
            out.append({"chunk_id": cid, "quote": quote, "verified": False,
                        "reason": "chunk_id was not in any tool result of this run"})
            continue
        status, ratio = check_quote(quote, src["text"])
        out.append({"chunk_id": cid, "quote": quote, "verified": status != "failed", "match": status, "ratio": ratio,
                    "solicitation": src["solicitation"], "file": src["file"], "location": src["location"],
                    "reason": None if status != "failed" else f"quote not found in chunk text (coverage {ratio})"})
    return out
