"""Question answering: rewrite (for follow-ups) -> initial retrieval -> agent tool loop -> citation check -> answer
or decline. The CLI, the UI and the evals all call `ask()`."""
from __future__ import annotations

import json
import time

from ..config import LLMConfig
from ..llm import LLM
from ..trace import Tracer
from . import tools as T
from .citations import verify
from .loop import run_loop
from .prompts import CITATION_RETRY, PROMPT_VERSION, QA_SYSTEM, QA_USER, REWRITE_SYSTEM

# Prompt size is the main cost on CPU (~25-55 tokens/s prompt processing): 6 passages x 600 chars ~ 1.2k tokens
INITIAL_K = 6


def ask(question: str, scope: str = "all", history: list[dict] | None = None, llm: LLM | None = None,
        max_steps: int = 8, run_id: str | None = None, listener=None) -> dict:
    """history: [{'question':..., 'answer':...}, ...] from earlier turns of the same chat."""
    llm = llm or LLM(LLMConfig())
    tr = Tracer("question", {"question": question, "scope": scope, "model": llm.cfg.model,
                             "server": llm.cfg.base_url, "llm": llm.cfg.public()}, PROMPT_VERSION, run_id=run_id)
    if listener:
        tr.listeners.append(listener)
    t0 = time.time()

    # 1. rewrite follow-up questions into standalone ones
    q = question
    if history:
        conv = "\n".join(f"Q: {h['question']}\nA: {h.get('answer', '')[:400]}" for h in history[-4:])
        r = llm.chat([{"role": "system", "content": REWRITE_SYSTEM},
                      {"role": "user", "content": f"Conversation:\n{conv}\n\nLatest question: {question}"}],
                     tracer=tr, label="rewrite", json_mode=True)
        try:
            q = json.loads(r["content"] or "{}").get("question") or question
        except json.JSONDecodeError:
            q = question
        tr.log("rewrite", input=question, output=q, parent_step=r.get("step"))

    # 2. initial retrieval over the chosen scope (the model can search again with its own queries)
    seen: dict[str, dict] = {}
    searched: list[dict] = []
    t1 = time.time()
    search_scope = None if scope in (None, "", "all") else scope
    if search_scope is None:
        # constraint: if the question names exactly one solicitation, the first search is limited to it
        # (with scope 'all', passages from 8 packages crowd out the right one; the model can still search 'all')
        folder, nums = T.resolve_solicitation(q)
        tr.log("scope_resolution", input={"question": q, "numbers_found": nums},
               output={"initial_search_scope": folder or "all"}, latency_ms=(time.time() - t1) * 1000)
        search_scope = folder
    init = T.get_index().search(q, search_scope, k=INITIAL_K)
    for x in init:
        seen[x["chunk_id"]] = x
    searched.append({"query": q, "solicitation": search_scope or "all", "results": len(init)})
    rstep = tr.log("retrieval", tool="search", input={"query": q, "solicitation": search_scope or "all", "k": INITIAL_K, "initial": True},
                   output=[{k: x.get(k) for k in ("chunk_id", "file", "location", "found_by", "scores", "fused")}
                           for x in init],
                   latency_ms=(time.time() - t1) * 1000, extra={"n_results": len(init),
                                                                 "index": T.get_index().meta.get("index_version",
                                                                                                 T.get_index().meta.get("warning"))})
    tr.log("context", input="passages placed in the prompt", output=[x["chunk_id"] for x in init], parent_step=rstep,
           extra={"passage_chars_cap": T.PASSAGE_CHARS})

    def search_logged(**kw):
        text, res = T.search(**kw)
        searched.append({"query": kw.get("query"), "solicitation": kw.get("solicitation", "all"), "results": len(res)})
        return text, res

    funcs = dict(T.TOOL_FUNCS, search=search_logged)

    def validate(args, seen_):
        found = bool(args.get("found", True))
        answer = str(args.get("answer", "")).strip()
        cits = verify(args.get("citations") or [], seen_)
        good = [c for c in cits if c["verified"]]
        bad = [c for c in cits if not c["verified"]]
        res = {"question": question, "rewritten": q if q != question else None, "scope": scope, "answer": answer,
               "citations": good, "failed_citations": bad, "searched": searched}
        if not found:
            res.update(status="not_found", decision_reason="model reported the documents do not contain the answer"
                       + (f"; searched {len(searched)} queries" if searched else ""))
            return True, res, None
        if good and not bad:
            res.update(status="answered", decision_reason=f"all {len(good)} citations verified against source text")
            return True, res, None
        if good:
            res.update(status="answered", decision_reason=f"{len(good)} citations verified; {len(bad)} failed and were removed")
            return False, res, CITATION_RETRY.format(problems="; ".join(f"{c['chunk_id']}: {c['reason']}" for c in bad))
        res.update(status="declined", answer="I could not verify an answer in the documents. "
                   "Nothing I found could be confirmed against the source text.",
                   draft_answer=answer,
                   decision_reason="declined: no citation could be verified" if cits else "declined: answer had no citations")
        return False, res, CITATION_RETRY.format(problems="; ".join(f"{c['chunk_id']}: {c['reason']}" for c in bad)
                                                 or "no citations given")

    messages = [{"role": "system", "content": QA_SYSTEM},
                {"role": "user", "content": QA_USER.format(question=q, scope=scope,
                                                           results="\n\n".join(T.fmt_passage(x) for x in init) or "none")}]
    out = run_loop(llm, tr, messages, T.QA_TOOLS, "final_answer", validate, max_steps=max_steps, funcs=funcs, seen=seen)

    res = out.get("result") or {"question": question, "scope": scope, "status": "declined", "citations": [],
                                "failed_citations": [], "searched": searched,
                                "answer": "I could not produce a verified answer.", "decision_reason": out["reason"]}
    if out["status"] != "finished":
        if res.get("status") in ("answered", "not_found") and out.get("result"):
            res["decision_reason"] = f"{res.get('decision_reason')} (run ended: {out['status']})"
        else:
            res.update(status="declined", answer="I could not produce a verified answer.",
                       decision_reason=f"run ended: {out['status']} — {out['reason']}", draft_answer=out.get("draft"))
    res.update(run_id=tr.run_id, model=llm.cfg.model, server=llm.cfg.base_url, prompt_version=PROMPT_VERSION,
               seconds=round(time.time() - t0, 1))
    for c in res.get("citations", []):
        ch = T.get_index().get(c["chunk_id"])
        if ch:
            c.update(text=ch["text"], location_detail=ch["location"], parse_method=ch["method"])
    tr.log("final", input={"status": out["status"]}, output={k: res.get(k) for k in ("status", "answer", "decision_reason")},
           extra={"citations_verified": len(res.get("citations", [])),
                  "citations_failed": len(res.get("failed_citations", []))})
    tr.finish(out["status"] if out["status"] != "finished" else "finished", res, res.get("decision_reason"))
    return res
